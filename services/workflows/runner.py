"""Unified WorkflowRunner loading YAML workflow configs onto the shared WorkflowEngine."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from core.gateway import LLMGateway
from core.mcp_client import MCPToolClient
from core.rag import HybridRetriever
from core.tracing import Tracer
from core.workflow_config import WorkflowConfig, load_workflow_config
from core.workflow_engine import WorkflowEngine

DEFAULT_CONFIGS_DIR = Path(__file__).resolve().parent / "configs"
DEFAULT_POLICIES_DIR = Path(__file__).resolve().parent / "policies"


class WorkflowRunner:
    """Loads declarative workflow configs and runs them on the shared WorkflowEngine."""

    def __init__(
        self,
        *,
        retriever: HybridRetriever,
        gateway: LLMGateway,
        mcp_clients: dict[str, MCPToolClient],
        tracer: Tracer | None = None,
        checkpointer: Any | None = None,
        configs_dir: Path | None = None,
        policies_dir: Path | None = None,
    ) -> None:
        self.retriever = retriever
        self.gateway = gateway
        self.mcp_clients = mcp_clients
        self.tracer = tracer
        self.checkpointer = checkpointer
        self.configs_dir = configs_dir or DEFAULT_CONFIGS_DIR
        self.policies_dir = policies_dir or DEFAULT_POLICIES_DIR
        self._configs: dict[str, WorkflowConfig] = {}
        self._engines: dict[str, WorkflowEngine] = {}
        self._load_configs()

    def _load_configs(self) -> None:
        for yaml_path in sorted(self.configs_dir.glob("*.yaml")):
            cfg = load_workflow_config(yaml_path)
            self._configs[cfg.workflow_id] = cfg

    def seed_policies(self, retriever: HybridRetriever | None = None) -> dict[str, int]:
        """Ingest procurement and IT change policy documents with role tags."""
        target = retriever or self.retriever
        counts: dict[str, int] = {}

        proc_policy = self.policies_dir / "procurement_policy.md"
        if proc_policy.exists():
            counts["procurement_policy.md"] = target.ingest(
                proc_policy,
                department="finance",
                allowed_roles=["FINANCE", "ADMIN"],
            )

        it_policy = self.policies_dir / "it_change_policy.md"
        if it_policy.exists():
            counts["it_change_policy.md"] = target.ingest(
                it_policy,
                department="it",
                allowed_roles=["DEVELOPER", "IT_LEAD", "ADMIN"],
            )

        return counts

    def list_workflows(self) -> list[str]:
        """Return sorted list of loaded workflow IDs."""
        return sorted(self._configs.keys())

    def get_config(self, workflow_id: str) -> WorkflowConfig:
        """Return the loaded WorkflowConfig for workflow_id."""
        if workflow_id not in self._configs:
            raise KeyError(f"Unknown workflow_id: {workflow_id}")
        return self._configs[workflow_id]

    def _get_engine(self, workflow_id: str) -> WorkflowEngine:
        if workflow_id not in self._engines:
            cfg = self.get_config(workflow_id)
            self._engines[workflow_id] = WorkflowEngine(
                cfg,
                retriever=self.retriever,
                gateway=self.gateway,
                mcp_clients=self.mcp_clients,
                tracer=self.tracer,
                checkpointer=self.checkpointer,
            )
        return self._engines[workflow_id]

    def start(
        self,
        workflow_id: str,
        run_id: str,
        *,
        role: str,
        request: dict[str, Any],
    ) -> dict[str, Any]:
        """Start a workflow run by workflow_id."""
        return self._get_engine(workflow_id).start_run(run_id, role=role, request=request)

    def resume(
        self,
        workflow_id: str,
        run_id: str,
        *,
        approved: bool,
        reviewer: str,
        comment: str = "",
    ) -> dict[str, Any]:
        """Resume a paused workflow run by workflow_id."""
        return self._get_engine(workflow_id).resume_run(
            run_id,
            approved=approved,
            reviewer=reviewer,
            comment=comment,
        )
