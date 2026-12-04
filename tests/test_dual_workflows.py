"""End-to-end tests proving Procurement and IT Change run on the same WorkflowEngine."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import create_engine

from core.config import Settings
from core.gateway import LLMGateway
from core.mcp_client import MCPToolClient
from core.rag import HybridRetriever, InMemoryChunkStore
from core.workflow_engine import create_checkpointer
from services.legacy_erp import LegacyERPService, seed_legacy_erp
from services.legacy_erp.db import get_erp_session_factory
from services.legacy_erp.models import ERPBase
from services.mcp_servers import create_erp_mcp, create_it_change_mcp
from services.workflows import WorkflowRunner


class FakeOpenAIClient:
    """Offline fake OpenAI client for dual-workflow tests."""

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
                    message=SimpleNamespace(content="policy threshold compliance blast radius")
                )
            ],
            usage=SimpleNamespace(prompt_tokens=20, completion_tokens=10, total_tokens=30),
        )


def _build_runner(
    erp_service: LegacyERPService,
    store: InMemoryChunkStore,
    checkpointer=None,
) -> WorkflowRunner:
    gateway = LLMGateway(settings=Settings(_env_file=None), client=FakeOpenAIClient())
    retriever = HybridRetriever(gateway=gateway, store=store)
    mcp_clients = {
        "erp": MCPToolClient(create_erp_mcp(erp_service)),
        "it_change": MCPToolClient(create_it_change_mcp()),
    }
    return WorkflowRunner(
        retriever=retriever,
        gateway=gateway,
        mcp_clients=mcp_clients,
        checkpointer=checkpointer or create_checkpointer("memory"),
    )


def _build_erp(tmp_path: Path) -> LegacyERPService:
    engine = create_engine(f"sqlite:///{tmp_path / 'erp.db'}")
    ERPBase.metadata.create_all(engine)
    session_factory = get_erp_session_factory(engine)
    with session_factory() as session:
        seed_legacy_erp(session)
    return LegacyERPService(session_factory)


def test_list_workflows_discovers_both_configs(tmp_path: Path) -> None:
    """WorkflowRunner loads procurement, it_change, and any dropped YAML configs."""
    erp = _build_erp(tmp_path)
    runner = _build_runner(erp, InMemoryChunkStore())
    workflows = runner.list_workflows()
    assert {"it_change", "ops_vendor_order", "procurement"}.issubset(workflows)


def test_procurement_workflow_auto_and_restart_resume(tmp_path: Path) -> None:
    """Workflow A: low-value auto-approves; high-value pauses and resumes after restart."""
    erp = _build_erp(tmp_path)
    store = InMemoryChunkStore()
    checkpointer = create_checkpointer("memory")
    runner1 = _build_runner(erp, store, checkpointer)
    runner1.seed_policies()

    low_res = runner1.start(
        "procurement",
        "proc-low-1",
        role="FINANCE",
        request={
            "vendor_id": "VND-1001",
            "erp_dept": "FIN",
            "amount": 40000.0,
            "description": "Warehouse barcode scanners",
        },
    )
    assert low_res["status"] == "COMPLETED"
    assert any(
        po["ITM_DESC"] == "Warehouse barcode scanners" and po["STS_CD"] == "DRFT"
        for po in erp.list_vendor_pos("VND-1001")
    )

    paused = runner1.start(
        "procurement",
        "proc-high-1",
        role="FINANCE",
        request={
            "vendor_id": "VND-1001",
            "erp_dept": "FIN",
            "amount": 150000.0,
            "description": "Automated conveyor motor",
        },
    )
    assert paused["status"] == "AWAITING_APPROVAL"

    runner2 = _build_runner(erp, store, checkpointer)
    resumed = runner2.resume(
        "procurement",
        "proc-high-1",
        approved=True,
        reviewer="FIN_MGR",
        comment="Approved capex",
    )
    assert resumed["status"] == "COMPLETED"
    assert any(
        po["ITM_DESC"] == "Automated conveyor motor" and po["STS_CD"] == "DRFT"
        for po in erp.list_vendor_pos("VND-1001")
    )


def test_it_change_workflow_auto_and_restart_resume(tmp_path: Path) -> None:
    """Workflow B: low-risk auto-approves; critical service pauses and resumes after restart."""
    erp = _build_erp(tmp_path)
    store = InMemoryChunkStore()
    checkpointer = create_checkpointer("memory")
    runner1 = _build_runner(erp, store, checkpointer)
    runner1.seed_policies()

    low_res = runner1.start(
        "it_change",
        "it-low-1",
        role="DEVELOPER",
        request={
            "service_name": "reporting-worker",
            "description": "Update CSV batch size",
        },
    )
    assert low_res["status"] == "COMPLETED"
    assert low_res["risk_level"] == "LOW"

    paused = runner1.start(
        "it_change",
        "it-high-1",
        role="DEVELOPER",
        request={
            "service_name": "payments-api",
            "description": "Deploy settlement retry upgrade",
        },
    )
    assert paused["status"] == "AWAITING_APPROVAL"
    assert paused["risk_level"] == "HIGH"

    runner2 = _build_runner(erp, store, checkpointer)
    resumed = runner2.resume(
        "it_change",
        "it-high-1",
        approved=True,
        reviewer="IT_LEAD_01",
        comment="Maintenance window confirmed",
    )
    assert resumed["status"] == "COMPLETED"
