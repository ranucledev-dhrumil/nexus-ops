"""FastAPI TestClient tests for JWT RBAC, masked audit logs, and blocked access."""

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
from core.workflow_engine import create_sqlite_checkpointer
from services.api import create_app
from services.governance import AuditLogger, issue_token
from services.legacy_erp import LegacyERPService, seed_legacy_erp
from services.legacy_erp.db import get_erp_session_factory
from services.legacy_erp.models import ERPBase
from services.mcp_servers import create_erp_mcp, create_it_change_mcp
from services.workflows import WorkflowRunner


class FakeOpenAIClient:
    """Offline fake OpenAI client for API governance tests."""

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
                    message=SimpleNamespace(content="procurement approval threshold policy")
                )
            ],
            usage=SimpleNamespace(prompt_tokens=20, completion_tokens=10, total_tokens=30),
        )


def _build_test_client(tmp_path: Path) -> tuple[TestClient, Settings]:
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
        checkpointer=create_sqlite_checkpointer(tmp_path / "checkpoints.db"),
    )
    runner.seed_policies()

    app = create_app(settings=settings, runner=runner, audit_logger=audit_logger)
    return TestClient(app), settings


def _auth_header(sub: str, role: str, dept: str, settings: Settings) -> dict[str, str]:
    token = issue_token(sub, role, dept, settings=settings)
    return {"Authorization": f"Bearer {token}"}


def test_health_and_unauthenticated_rejection(tmp_path: Path) -> None:
    """/health is public; protected routes reject missing bearer tokens with 401."""
    client, _ = _build_test_client(tmp_path)

    assert client.get("/health").status_code == 200
    assert client.get("/workflows").status_code == 401


def test_audit_endpoint_masks_bank_account_pii(tmp_path: Path) -> None:
    """Blueprint check: bank account number in prompt/request is masked in GET /audit."""
    client, settings = _build_test_client(tmp_path)
    fin_headers = _auth_header("fin-user-1", "FINANCE", "finance", settings)

    resp = client.post(
        "/workflows/procurement/start",
        headers=fin_headers,
        json={
            "run_id": "api-proc-pii-1",
            "request": {
                "vendor_id": "VND-1001",
                "erp_dept": "FIN",
                "amount": 35000.0,
                "description": "Pay ACCT-9012-3401 for sensors",
            },
        },
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "COMPLETED"

    audit_resp = client.get("/audit", headers=fin_headers)
    assert audit_resp.status_code == 200
    events = audit_resp.json()["events"]
    assert len(events) >= 1
    desc = events[0]["payload_json"]["request"]["description"]
    assert "[REDACTED:BANK_ACCOUNT]" in desc
    assert "ACCT-9012-3401" not in desc


def test_rbac_blocks_guest_and_non_approver_then_allows_manager(tmp_path: Path) -> None:
    """Blueprint check: GUEST is blocked (403 + BLOCKED audit); only FINANCE_MANAGER resumes."""
    client, settings = _build_test_client(tmp_path)
    guest_headers = _auth_header("guest-1", "GUEST", "public", settings)
    fin_headers = _auth_header("fin-1", "FINANCE", "finance", settings)
    mgr_headers = _auth_header("mgr-1", "FINANCE_MANAGER", "finance", settings)

    blocked_start = client.post(
        "/workflows/procurement/start",
        headers=guest_headers,
        json={
            "run_id": "api-guest-1",
            "request": {
                "vendor_id": "VND-1001",
                "erp_dept": "FIN",
                "amount": 20000.0,
                "description": "Unauthorized order",
            },
        },
    )
    assert blocked_start.status_code == 403

    audit_events = client.get("/audit", headers=fin_headers).json()["events"]
    assert any(
        ev["run_id"] == "api-guest-1" and ev["status"] == "BLOCKED" for ev in audit_events
    )

    paused = client.post(
        "/workflows/procurement/start",
        headers=fin_headers,
        json={
            "run_id": "api-high-1",
            "request": {
                "vendor_id": "VND-1001",
                "erp_dept": "FIN",
                "amount": 150000.0,
                "description": "High value CNC unit",
            },
        },
    )
    assert paused.status_code == 200
    assert paused.json()["status"] == "AWAITING_APPROVAL"

    denied_resume = client.post(
        "/workflows/procurement/resume",
        headers=fin_headers,
        json={"run_id": "api-high-1", "approved": True, "comment": "self approve"},
    )
    assert denied_resume.status_code == 403

    approved_resume = client.post(
        "/workflows/procurement/resume",
        headers=mgr_headers,
        json={"run_id": "api-high-1", "approved": True, "comment": "Approved by manager"},
    )
    assert approved_resume.status_code == 200
    assert approved_resume.json()["status"] == "COMPLETED"


def test_rag_query_blocks_guest_from_finance_docs(tmp_path: Path) -> None:
    """Blueprint check: GUEST gets 0 finance chunks via /rag/query; FINANCE gets >= 1."""
    client, settings = _build_test_client(tmp_path)
    guest_headers = _auth_header("guest-1", "GUEST", "public", settings)
    fin_headers = _auth_header("fin-1", "FINANCE", "finance", settings)

    guest_resp = client.post(
        "/rag/query",
        headers=guest_headers,
        json={"query": "procurement approval threshold", "department": "finance"},
    )
    assert guest_resp.status_code == 200
    assert guest_resp.json()["count"] == 0
    assert guest_resp.json()["chunks"] == []

    fin_resp = client.post(
        "/rag/query",
        headers=fin_headers,
        json={"query": "procurement approval threshold", "department": "finance"},
    )
    assert fin_resp.status_code == 200
    assert fin_resp.json()["count"] >= 1
