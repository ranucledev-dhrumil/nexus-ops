"""End-to-end verification that ops_vendor_order.yaml runs with zero engine code changes."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from core.config import Settings
from core.db import Base, get_session_factory
from core.gateway import LLMGateway
from core.mcp_client import MCPToolClient
from core.rag import HybridRetriever, InMemoryChunkStore
from core.workflow_engine import create_checkpointer
from services.api import create_app
from services.governance import AuditLogger, issue_token
from services.legacy_erp import LegacyERPService, seed_legacy_erp
from services.legacy_erp.db import get_erp_session_factory
from services.legacy_erp.models import ERPBase
from services.mcp_servers import create_erp_mcp, create_it_change_mcp
from services.workflows import WorkflowRunner


class FakeOpenAIClient:
    """Offline fake OpenAI client for config-driven workflow tests."""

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
                    message=SimpleNamespace(content="vendor risk budget threshold policy")
                )
            ],
            usage=SimpleNamespace(prompt_tokens=20, completion_tokens=10, total_tokens=30),
        )


def _build_env(tmp_path: Path) -> tuple[TestClient, LegacyERPService, Settings]:
    settings = Settings(_env_file=None)

    audit_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(audit_engine)
    audit_logger = AuditLogger(get_session_factory(audit_engine))

    erp_engine = create_engine(f"sqlite:///{tmp_path / 'erp.db'}")
    ERPBase.metadata.create_all(erp_engine)
    erp_session_factory = get_erp_session_factory(erp_engine)
    with erp_session_factory() as session:
        seed_legacy_erp(session)
    erp_service = LegacyERPService(erp_session_factory)

    gateway = LLMGateway(settings=settings, client=FakeOpenAIClient())
    retriever = HybridRetriever(gateway=gateway, store=InMemoryChunkStore())
    runner = WorkflowRunner(
        retriever=retriever,
        gateway=gateway,
        mcp_clients={
            "erp": MCPToolClient(create_erp_mcp(erp_service)),
            "it_change": MCPToolClient(create_it_change_mcp()),
        },
        checkpointer=create_checkpointer("memory"),
    )
    runner.seed_policies()

    app = create_app(settings=settings, runner=runner, audit_logger=audit_logger)
    return TestClient(app), erp_service, settings


def _auth_header(sub: str, role: str, dept: str, settings: Settings) -> dict[str, str]:
    token = issue_token(sub, role, dept, settings=settings)
    return {"Authorization": f"Bearer {token}"}


def test_ops_vendor_order_discovered_and_auto_approved(tmp_path: Path) -> None:
    """New YAML workflow is auto-discovered by API and auto-approves below $5,000."""
    client, erp, settings = _build_env(tmp_path)
    fin_headers = _auth_header("fin-1", "FINANCE", "finance", settings)

    wf_resp = client.get("/workflows", headers=fin_headers)
    assert wf_resp.status_code == 200
    assert "ops_vendor_order" in wf_resp.json()["workflows"]

    start_resp = client.post(
        "/workflows/ops_vendor_order/start",
        headers=fin_headers,
        json={
            "run_id": "ops-low-1",
            "request": {
                "vendor_id": "VND-1001",
                "amount": 2500.0,
                "description": "Emergency conveyor belt sensor",
            },
        },
    )
    assert start_resp.status_code == 200
    body = start_resp.json()
    assert body["status"] == "COMPLETED"
    assert body["risk_level"] == "LOW"
    assert body["execution_result"]["output"]["department"] == "OPS"
    assert any(
        po["ITM_DESC"] == "Emergency conveyor belt sensor"
        and po["DEPT_CD"] == "OPS"
        and po["STS_CD"] == "DRFT"
        for po in erp.list_vendor_pos("VND-1001")
    )


def test_ops_vendor_order_escalates_and_resumes(tmp_path: Path) -> None:
    """Orders above $5,000 escalate to FINANCE_MANAGER and resume to COMPLETED."""
    client, erp, settings = _build_env(tmp_path)
    fin_headers = _auth_header("fin-1", "FINANCE", "finance", settings)
    mgr_headers = _auth_header("fin-mgr-1", "FINANCE_MANAGER", "finance", settings)

    paused = client.post(
        "/workflows/ops_vendor_order/start",
        headers=fin_headers,
        json={
            "run_id": "ops-high-1",
            "request": {
                "vendor_id": "VND-1001",
                "amount": 7500.0,
                "description": "Hydraulic pump assembly",
            },
        },
    )
    assert paused.status_code == 200
    assert paused.json()["status"] == "AWAITING_APPROVAL"
    assert paused.json()["risk_level"] == "HIGH"

    resumed = client.post(
        "/workflows/ops_vendor_order/resume",
        headers=mgr_headers,
        json={
            "run_id": "ops-high-1",
            "approved": True,
            "comment": "Approved for Ops maintenance",
        },
    )
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "COMPLETED"
    assert any(
        po["ITM_DESC"] == "Hydraulic pump assembly"
        and po["DEPT_CD"] == "OPS"
        and po["STS_CD"] == "DRFT"
        for po in erp.list_vendor_pos("VND-1001")
    )


def test_ops_vendor_order_blocks_unauthorized_role(tmp_path: Path) -> None:
    """DEVELOPER is blocked from running ops_vendor_order with 403."""
    client, _, settings = _build_env(tmp_path)
    dev_headers = _auth_header("dev-1", "DEVELOPER", "it", settings)

    resp = client.post(
        "/workflows/ops_vendor_order/start",
        headers=dev_headers,
        json={
            "run_id": "ops-unauth-1",
            "request": {
                "vendor_id": "VND-1001",
                "amount": 1000.0,
                "description": "Unauthorized order",
            },
        },
    )
    assert resp.status_code == 403
