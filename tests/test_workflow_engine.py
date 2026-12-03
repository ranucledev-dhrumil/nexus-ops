"""Tests for the configurable LangGraph workflow engine and durable approval resume."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import create_engine

from core.config import Settings
from core.gateway import LLMGateway
from core.mcp_client import MCPToolClient
from core.rag import HybridRetriever, InMemoryChunkStore
from core.workflow_config import ToolStepConfig, WorkflowConfig
from core.workflow_engine import WorkflowEngine, create_sqlite_checkpointer
from services.legacy_erp import LegacyERPService, seed_legacy_erp
from services.legacy_erp.db import get_erp_session_factory
from services.legacy_erp.models import ERPBase
from services.mcp_servers import create_erp_mcp


class FakeOpenAIClient:
    """Offline fake OpenAI client for workflow engine tests."""

    def __init__(self) -> None:
        self.chat = SimpleNamespace(completions=self)
        self.embeddings = self

    def create(self, *, model: str, **kwargs):
        if "input" in kwargs:
            texts: list[str] = kwargs["input"]
            return SimpleNamespace(
                data=[SimpleNamespace(embedding=[1.0, 0.5, 0.2]) for _ in texts],
                usage=SimpleNamespace(prompt_tokens=10 * len(texts), total_tokens=10 * len(texts)),
            )
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="procurement approval threshold vendor policy")
                )
            ],
            usage=SimpleNamespace(prompt_tokens=20, completion_tokens=10, total_tokens=30),
        )


def _build_procurement_config() -> WorkflowConfig:
    return WorkflowConfig(
        workflow_id="procurement",
        name="Procurement Quote Review",
        department="finance",
        allowed_roles=["FINANCE", "ADMIN"],
        policy_query_template="{description} {department} policy",
        lookup_tools=[
            ToolStepConfig(
                server_key="erp",
                tool_name="lookup_vendor",
                arg_mapping={"vendor_id_or_name": "vendor_id"},
            ),
            ToolStepConfig(
                server_key="erp",
                tool_name="check_budget",
                arg_mapping={"department": "erp_dept", "amount": "amount"},
            ),
        ],
        execute_tool=ToolStepConfig(
            server_key="erp",
            tool_name="create_draft_order",
            arg_mapping={
                "vendor_id": "vendor_id",
                "department": "erp_dept",
                "amount": "amount",
                "description": "description",
            },
        ),
        approval_amount_threshold=100000.0,
        escalate_risk_levels=["HIGH"],
        approver_role="FINANCE_MANAGER",
    )


def _setup_dependencies(tmp_path: Path) -> tuple[LegacyERPService, HybridRetriever, LLMGateway]:
    erp_engine = create_engine(f"sqlite:///{tmp_path / 'erp.db'}")
    ERPBase.metadata.create_all(erp_engine)
    session_factory = get_erp_session_factory(erp_engine)
    with session_factory() as session:
        seed_legacy_erp(session)
    erp_service = LegacyERPService(session_factory)

    policy_file = tmp_path / "procurement_policy.md"
    policy_file.write_text(
        "# Procurement Policy\nQuotes above Rs 1,00,000 require Finance Manager approval.",
        encoding="utf-8",
    )
    gateway = LLMGateway(settings=Settings(_env_file=None), client=FakeOpenAIClient())
    retriever = HybridRetriever(gateway=gateway, store=InMemoryChunkStore())
    retriever.ingest(policy_file, department="finance", allowed_roles=["FINANCE", "ADMIN"])
    return erp_service, retriever, gateway


def test_auto_approve_low_value_request(tmp_path: Path) -> None:
    """Low-value request runs straight to COMPLETED and creates a draft PO."""
    erp_service, retriever, gateway = _setup_dependencies(tmp_path)
    checkpointer = create_sqlite_checkpointer(tmp_path / "checkpoints.db")
    engine = WorkflowEngine(
        _build_procurement_config(),
        retriever=retriever,
        gateway=gateway,
        mcp_clients={"erp": MCPToolClient(create_erp_mcp(erp_service))},
        checkpointer=checkpointer,
    )

    result = engine.start_run(
        "run-low-1",
        role="FINANCE",
        request={
            "vendor_id": "VND-1001",
            "erp_dept": "FIN",
            "amount": 25000.0,
            "description": "Safety goggles",
        },
    )

    assert result["status"] == "COMPLETED"
    assert "__interrupt__" not in result
    assert result["execution_result"]["executed"] is True
    pos = erp_service.list_vendor_pos("VND-1001")
    assert any(po["ITM_DESC"] == "Safety goggles" and po["STS_CD"] == "DRFT" for po in pos)


def test_pause_and_resume_after_simulated_restart(tmp_path: Path) -> None:
    """Blueprint check: paused high-value run resumes cleanly on a new WorkflowEngine instance."""
    erp_service, retriever, gateway = _setup_dependencies(tmp_path)
    db_path = tmp_path / "checkpoints.db"
    config = _build_procurement_config()
    mcp_clients = {"erp": MCPToolClient(create_erp_mcp(erp_service))}

    engine_before_restart = WorkflowEngine(
        config,
        retriever=retriever,
        gateway=gateway,
        mcp_clients=mcp_clients,
        checkpointer=create_sqlite_checkpointer(db_path),
    )

    paused = engine_before_restart.start_run(
        "run-high-1",
        role="FINANCE",
        request={
            "vendor_id": "VND-1001",
            "erp_dept": "FIN",
            "amount": 150000.0,
            "description": "Precision CNC controller",
        },
    )

    assert paused["status"] == "AWAITING_APPROVAL"
    assert "__interrupt__" in paused
    assert not any(
        po["ITM_DESC"] == "Precision CNC controller"
        for po in erp_service.list_vendor_pos("VND-1001")
    )

    # Simulate service restart with a brand-new WorkflowEngine pointing to the same SQLite DB.
    engine_after_restart = WorkflowEngine(
        config,
        retriever=retriever,
        gateway=gateway,
        mcp_clients=mcp_clients,
        checkpointer=create_sqlite_checkpointer(db_path),
    )

    resumed = engine_after_restart.resume_run(
        "run-high-1",
        approved=True,
        reviewer="FIN_MGR",
        comment="Approved for Q4 capex",
    )

    assert resumed["status"] == "COMPLETED"
    assert resumed["execution_result"]["executed"] is True
    pos = erp_service.list_vendor_pos("VND-1001")
    assert any(
        po["ITM_DESC"] == "Precision CNC controller" and po["STS_CD"] == "DRFT" for po in pos
    )


def test_reject_paused_run_skips_execution(tmp_path: Path) -> None:
    """Resuming a paused run with approved=False sets REJECTED and skips draft PO creation."""
    erp_service, retriever, gateway = _setup_dependencies(tmp_path)
    engine = WorkflowEngine(
        _build_procurement_config(),
        retriever=retriever,
        gateway=gateway,
        mcp_clients={"erp": MCPToolClient(create_erp_mcp(erp_service))},
        checkpointer=create_sqlite_checkpointer(tmp_path / "checkpoints.db"),
    )

    paused = engine.start_run(
        "run-reject-1",
        role="FINANCE",
        request={
            "vendor_id": "VND-1001",
            "erp_dept": "FIN",
            "amount": 175000.0,
            "description": "Unplanned server rack",
        },
    )
    assert paused["status"] == "AWAITING_APPROVAL"

    rejected = engine.resume_run(
        "run-reject-1",
        approved=False,
        reviewer="FIN_MGR",
        comment="Over budget",
    )

    assert rejected["status"] == "REJECTED"
    assert rejected["execution_result"]["executed"] is False
    assert not any(
        po["ITM_DESC"] == "Unplanned server rack"
        for po in erp_service.list_vendor_pos("VND-1001")
    )
