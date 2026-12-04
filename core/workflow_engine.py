"""Reusable LangGraph workflow engine with durable checkpointing and approval interrupt."""

from __future__ import annotations

import asyncio
import re
from typing import Any, Literal, TypedDict

import psycopg
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from psycopg.rows import dict_row

from core.config import get_settings
from core.gateway import LLMGateway
from core.mcp_client import MCPToolClient
from core.rag import HybridRetriever
from core.tracing import Tracer, TraceSession
from core.workflow_config import ToolStepConfig, WorkflowConfig

_TOKEN_RE = re.compile(r"[a-z0-9]+")


class WorkflowState(TypedDict, total=False):
    """State passed across nodes of the reusable NexusOps workflow graph."""

    run_id: str
    workflow_id: str
    role: str
    department: str
    request: dict[str, Any]
    rewritten_query: str
    retrieved_chunks: list[dict[str, Any]]
    graded_chunks: list[dict[str, Any]]
    tool_results: dict[str, Any]
    risk_level: str
    risk_reasons: list[str]
    requires_approval: bool
    approval_decision: dict[str, Any]
    execution_result: dict[str, Any]
    status: str


def to_psycopg_conninfo(database_url: str) -> str:
    """Convert a SQLAlchemy psycopg URL to a libpq/psycopg3 connection URI."""
    if database_url.startswith("postgresql+psycopg://"):
        return "postgresql://" + database_url.removeprefix("postgresql+psycopg://")
    if database_url.startswith("postgres+psycopg://"):
        return "postgresql://" + database_url.removeprefix("postgres+psycopg://")
    return database_url


def create_checkpointer(
    backend: Literal["postgres", "memory"] = "postgres",
    database_url: str | None = None,
) -> Any:
    """Create a LangGraph checkpointer backed by PostgreSQL or in-memory storage."""
    if backend == "memory":
        return InMemorySaver()
    if backend == "postgres":
        url = database_url or get_settings().database_url
        conn = psycopg.Connection.connect(
            to_psycopg_conninfo(url),
            autocommit=True,
            row_factory=dict_row,
        )
        saver = PostgresSaver(conn)
        saver.setup()
        return saver
    raise ValueError(f"Unsupported checkpointer backend: {backend}")


class WorkflowEngine:
    """One configurable LangGraph StateGraph supporting any WorkflowConfig."""

    def __init__(
        self,
        config: WorkflowConfig,
        *,
        retriever: HybridRetriever,
        gateway: LLMGateway,
        mcp_clients: dict[str, MCPToolClient],
        tracer: Tracer | None = None,
        checkpointer: Any | None = None,
    ) -> None:
        self.config = config
        self.retriever = retriever
        self.gateway = gateway
        self.mcp_clients = mcp_clients
        self.tracer = tracer
        self.checkpointer = checkpointer
        self._active_trace: TraceSession | None = None
        self._graph = self._build_graph()

    def _build_graph(self):
        builder = StateGraph(WorkflowState)
        builder.add_node("intake", self._node_intake)
        builder.add_node("rewrite_and_retrieve", self._node_rewrite_and_retrieve)
        builder.add_node("grade_chunks", self._node_grade_chunks)
        builder.add_node("legacy_lookup", self._node_legacy_lookup)
        builder.add_node("score_risk", self._node_score_risk)
        builder.add_node("approval_gate", self._node_approval_gate)
        builder.add_node("execute_action", self._node_execute_action)

        builder.add_edge(START, "intake")
        builder.add_edge("intake", "rewrite_and_retrieve")
        builder.add_edge("rewrite_and_retrieve", "grade_chunks")
        builder.add_edge("grade_chunks", "legacy_lookup")
        builder.add_edge("legacy_lookup", "score_risk")
        builder.add_edge("score_risk", "approval_gate")
        builder.add_edge("approval_gate", "execute_action")
        builder.add_edge("execute_action", END)

        return builder.compile(checkpointer=self.checkpointer)

    def _node_intake(self, state: WorkflowState) -> dict[str, Any]:
        role = state.get("role", "")
        if "*" not in self.config.allowed_roles and role not in self.config.allowed_roles:
            raise PermissionError(
                f"Role '{role}' is not authorized for workflow '{self.config.workflow_id}'."
            )
        return {
            "workflow_id": self.config.workflow_id,
            "department": self.config.department,
            "status": "IN_PROGRESS",
        }

    def _node_rewrite_and_retrieve(self, state: WorkflowState) -> dict[str, Any]:
        request = state.get("request", {})
        template_vars = {"department": self.config.department, **request}
        try:
            base_query = self.config.policy_query_template.format(**template_vars)
        except KeyError:
            base_query = self.config.policy_query_template

        rewritten = base_query
        try:
            resp = self.gateway.chat(
                [
                    {
                        "role": "system",
                        "content": "Rewrite the policy lookup query concisely.",
                    },
                    {"role": "user", "content": base_query},
                ],
                tier="fast",
                department=self.config.department,
                workflow=self.config.workflow_id,
                trace=self._active_trace,
            )
            if resp.content.strip():
                rewritten = resp.content.strip()
        except Exception:
            rewritten = base_query

        chunks = self.retriever.retrieve(
            rewritten,
            role=state.get("role", ""),
            department=self.config.department,
            top_k=5,
            trace=self._active_trace,
        )
        serialized = [
            {
                "id": c.id,
                "source": c.source,
                "section": c.section,
                "content": c.content,
                "score": c.score,
            }
            for c in chunks
        ]
        return {"rewritten_query": rewritten, "retrieved_chunks": serialized}

    def _node_grade_chunks(self, state: WorkflowState) -> dict[str, Any]:
        query_tokens = set(_TOKEN_RE.findall(state.get("rewritten_query", "").lower()))
        graded: list[dict[str, Any]] = []
        for chunk in state.get("retrieved_chunks", []):
            chunk_tokens = set(
                _TOKEN_RE.findall(f"{chunk.get('section', '')} {chunk.get('content', '')}".lower())
            )
            if float(chunk.get("score", 0.0)) > 0.0 or (query_tokens & chunk_tokens):
                graded.append(chunk)
        return {"graded_chunks": graded}

    def _resolve_args(self, step: ToolStepConfig, request: dict[str, Any]) -> dict[str, Any]:
        resolved: dict[str, Any] = {}
        for param_name, source_key in step.arg_mapping.items():
            if source_key in request:
                resolved[param_name] = request[source_key]
            else:
                resolved[param_name] = source_key
        return resolved

    def _invoke_tool_step(self, step: ToolStepConfig, request: dict[str, Any]) -> Any:
        client = self.mcp_clients[step.server_key]
        args = self._resolve_args(step, request)
        return asyncio.run(client.call_tool(step.tool_name, args, trace=self._active_trace))

    def _node_legacy_lookup(self, state: WorkflowState) -> dict[str, Any]:
        request = state.get("request", {})
        results: dict[str, Any] = {}
        for step in self.config.lookup_tools:
            results[step.tool_name] = self._invoke_tool_step(step, request)
        return {"tool_results": results}

    def _node_score_risk(self, state: WorkflowState) -> dict[str, Any]:
        request = state.get("request", {})
        tool_results = state.get("tool_results", {})
        reasons: list[str] = []
        risk_level = "LOW"

        amount = request.get("amount")
        threshold = self.config.approval_amount_threshold
        if (
            amount is not None
            and threshold is not None
            and float(amount) > float(threshold)
        ):
            risk_level = "HIGH"
            reasons.append(f"Amount {float(amount):.2f} exceeds threshold {float(threshold):.2f}")

        vendor_info = tool_results.get("lookup_vendor")
        if isinstance(vendor_info, dict) and vendor_info.get("found"):
            if vendor_info.get("status") == "HOLD":
                risk_level = "HIGH"
                reasons.append("Vendor status is HOLD")
            if vendor_info.get("risk_tier") == "H":
                risk_level = "HIGH"
                reasons.append("Vendor risk tier is HIGH")

        budget_info = tool_results.get("check_budget")
        if isinstance(budget_info, dict) and budget_info.get("found"):
            if not budget_info.get("sufficient", True):
                risk_level = "HIGH"
                reasons.append("Department budget is insufficient or frozen")

        dep_info = tool_results.get("lookup_system_dependencies")
        if isinstance(dep_info, dict):
            if dep_info.get("tier") == "critical":
                risk_level = "HIGH"
                reasons.append("Target service tier is critical")
            if int(dep_info.get("blast_radius_count", 0)) >= 3:
                risk_level = "HIGH"
                reasons.append(
                    f"Blast radius count is {int(dep_info.get('blast_radius_count', 0))}"
                )

        if not reasons:
            reasons.append("All policy and risk checks within auto-approve thresholds")

        requires_approval = risk_level in self.config.escalate_risk_levels
        return {
            "risk_level": risk_level,
            "risk_reasons": reasons,
            "requires_approval": requires_approval,
        }

    def _node_approval_gate(self, state: WorkflowState) -> dict[str, Any]:
        if not state.get("requires_approval", False):
            return {
                "approval_decision": {
                    "approved": True,
                    "reviewer": "AUTO",
                    "comment": "Auto-approved below escalation threshold",
                }
            }

        decision = interrupt(
            {
                "workflow_id": self.config.workflow_id,
                "risk_level": state.get("risk_level", "HIGH"),
                "risk_reasons": state.get("risk_reasons", []),
                "approver_role": self.config.approver_role,
                "request": state.get("request", {}),
            }
        )
        return {"approval_decision": decision}

    def _node_execute_action(self, state: WorkflowState) -> dict[str, Any]:
        decision = state.get("approval_decision") or {}
        if not decision.get("approved", False):
            return {
                "status": "REJECTED",
                "execution_result": {
                    "executed": False,
                    "reviewer": decision.get("reviewer"),
                    "comment": decision.get("comment", ""),
                },
            }

        if self.config.execute_tool is not None:
            tool_out = self._invoke_tool_step(self.config.execute_tool, state.get("request", {}))
            return {
                "status": "COMPLETED",
                "execution_result": {
                    "executed": True,
                    "tool": self.config.execute_tool.tool_name,
                    "output": tool_out,
                },
            }

        return {
            "status": "COMPLETED",
            "execution_result": {"executed": True},
        }

    def start_run(
        self,
        run_id: str,
        *,
        role: str,
        request: dict[str, Any],
    ) -> dict[str, Any]:
        """Start a workflow run; pauses with '__interrupt__' if human approval is required."""
        thread_cfg = {"configurable": {"thread_id": run_id}}
        initial_state: WorkflowState = {
            "run_id": run_id,
            "workflow_id": self.config.workflow_id,
            "role": role,
            "department": self.config.department,
            "request": dict(request),
        }

        if self.tracer is not None:
            with self.tracer.start_trace(
                f"workflow.{self.config.workflow_id}.start",
                workflow=self.config.workflow_id,
                department=self.config.department,
                metadata={"run_id": run_id, "role": role},
            ) as trace:
                self._active_trace = trace
                try:
                    result = self._graph.invoke(initial_state, config=thread_cfg)
                finally:
                    self._active_trace = None
        else:
            result = self._graph.invoke(initial_state, config=thread_cfg)

        output = dict(result)
        if "__interrupt__" in output:
            output["status"] = "AWAITING_APPROVAL"
        return output

    def resume_run(
        self,
        run_id: str,
        *,
        approved: bool,
        reviewer: str,
        comment: str = "",
    ) -> dict[str, Any]:
        """Resume a paused workflow run from its persisted checkpoint."""
        thread_cfg = {"configurable": {"thread_id": run_id}}
        payload = {"approved": approved, "reviewer": reviewer, "comment": comment}

        if self.tracer is not None:
            with self.tracer.start_trace(
                f"workflow.{self.config.workflow_id}.resume",
                workflow=self.config.workflow_id,
                department=self.config.department,
                metadata={"run_id": run_id, "reviewer": reviewer, "approved": approved},
            ) as trace:
                self._active_trace = trace
                try:
                    result = self._graph.invoke(Command(resume=payload), config=thread_cfg)
                finally:
                    self._active_trace = None
        else:
            result = self._graph.invoke(Command(resume=payload), config=thread_cfg)

        return dict(result)
