"""Tests for pending approvals, Ops metrics, override-rate alerts, and dev auth."""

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
from services.governance import AuditLogger, OpsTracker
from services.legacy_erp import LegacyERPService, seed_legacy_erp
from services.legacy_erp.db import get_erp_session_factory
from services.legacy_erp.models import ERPBase
from services.mcp_servers import create_erp_mcp, create_it_change_mcp
from services.workflows import WorkflowRunner


class FakeOpenAIClient:
    """Offline fake OpenAI client for ops and approvals tests."""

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


def _build_client(tmp_path: Path, *, override_threshold: float = 0.25) -> TestClient:
    settings = Settings(_env_file=None, override_alert_threshold=override_threshold)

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

    app = create_app(
        settings=settings,
        runner=runner,
        audit_logger=audit_logger,
        ops_tracker=OpsTracker(),
    )
    return TestClient(app)


def _dev_auth(client: TestClient, sub: str, role: str, department: str) -> dict[str, str]:
    resp = client.post(
        "/auth/dev-token",
        json={"sub": sub, "role": role, "department": department},
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_dev_token_and_pending_approval_lifecycle(tmp_path: Path) -> None:
    """High-value run appears in /approvals/pending with masked PII and clears on resume."""
    client = _build_client(tmp_path)
    fin_headers = _dev_auth(client, "fin-1", "FINANCE", "finance")
    mgr_headers = _dev_auth(client, "mgr-1", "FINANCE_MANAGER", "finance")

    start_resp = client.post(
        "/workflows/procurement/start",
        headers=fin_headers,
        json={
            "run_id": "ops-pending-1",
            "request": {
                "vendor_id": "VND-1001",
                "erp_dept": "FIN",
                "amount": 150000.0,
                "description": "High-value valve order ACCT-9012-3401",
            },
        },
    )
    assert start_resp.status_code == 200
    assert start_resp.json()["status"] == "AWAITING_APPROVAL"

    pending = client.get("/approvals/pending", headers=mgr_headers).json()["pending"]
    assert len(pending) == 1
    assert pending[0]["run_id"] == "ops-pending-1"
    assert "[REDACTED:BANK_ACCOUNT]" in pending[0]["request"]["description"]
    assert "ACCT-9012-3401" not in pending[0]["request"]["description"]

    resume_resp = client.post(
        "/workflows/procurement/resume",
        headers=mgr_headers,
        json={"run_id": "ops-pending-1", "approved": True, "comment": "Looks good"},
    )
    assert resume_resp.status_code == 200
    assert resume_resp.json()["status"] == "COMPLETED"

    pending_after = client.get("/approvals/pending", headers=mgr_headers).json()["pending"]
    assert pending_after == []


def test_override_rate_alert_triggers_in_ops_metrics(tmp_path: Path) -> None:
    """Blueprint check: human rejections above override_alert_threshold trigger an alert."""
    client = _build_client(tmp_path, override_threshold=0.25)
    fin_headers = _dev_auth(client, "fin-1", "FINANCE", "finance")
    mgr_headers = _dev_auth(client, "mgr-1", "FINANCE_MANAGER", "finance")

    client.post(
        "/workflows/procurement/start",
        headers=fin_headers,
        json={
            "run_id": "ops-reject-1",
            "request": {
                "vendor_id": "VND-1001",
                "erp_dept": "FIN",
                "amount": 180000.0,
                "description": "Unapproved server cluster",
            },
        },
    )
    client.post(
        "/workflows/procurement/resume",
        headers=mgr_headers,
        json={"run_id": "ops-reject-1", "approved": False, "comment": "Rejected"},
    )

    metrics_resp = client.get("/ops/metrics", headers=mgr_headers)
    assert metrics_resp.status_code == 200
    metrics = metrics_resp.json()

    assert metrics["total_runs"] == 1
    assert metrics["reviewed_runs"] == 1
    assert metrics["human_overrides"] == 1
    assert metrics["override_rate"] == 1.0
    assert metrics["runs_by_workflow"]["procurement"] == 1
    assert metrics["avg_latency_ms"] >= 0.0
    assert "finance" in metrics["spend_by_department"]
    assert any(alert["code"] == "OVERRIDE_RATE_HIGH" for alert in metrics["alerts"])


def test_guest_blocked_from_approvals_and_ops(tmp_path: Path) -> None:
    """GUEST role receives 403 on /approvals/pending and /ops/metrics."""
    client = _build_client(tmp_path)
    guest_headers = _dev_auth(client, "guest-1", "GUEST", "public")

    assert client.get("/approvals/pending", headers=guest_headers).status_code == 403
    assert client.get("/ops/metrics", headers=guest_headers).status_code == 403


def test_ops_tracker_persists_pending_approvals_across_instances() -> None:
    """PendingApproval DB table preserves paused runs across brand-new OpsTracker instances."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = get_session_factory(engine)

    tracker_before = OpsTracker(session_factory)
    tracker_before.record_run_start(
        run_id="persist-1",
        workflow_id="procurement",
        department="finance",
        status="AWAITING_APPROVAL",
        risk_level="HIGH",
        risk_reasons=["Amount exceeds threshold"],
        approver_role="FINANCE_MANAGER",
        request={"description": "Pay ACCT-9012-3401"},
        latency_ms=12.5,
    )

    tracker_after = OpsTracker(session_factory)
    pending = tracker_after.list_pending_approvals()
    assert len(pending) == 1
    assert pending[0]["run_id"] == "persist-1"
    assert "[REDACTED:BANK_ACCOUNT]" in pending[0]["request"]["description"]

    tracker_after.record_run_resume(
        run_id="persist-1",
        workflow_id="procurement",
        department="finance",
        status="COMPLETED",
        approved=True,
        reviewer="mgr-1",
        comment="ok",
        latency_ms=8.0,
    )
    assert OpsTracker(session_factory).list_pending_approvals() == []


def test_ops_tracker_persists_metrics_and_alerts_across_instances() -> None:
    """OpsEvent DB table preserves counters, override_rate, and alerts across instances."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = get_session_factory(engine)
    gateway = LLMGateway(settings=Settings(_env_file=None), client=FakeOpenAIClient())

    tracker_before = OpsTracker(session_factory)
    tracker_before.record_run_start(
        run_id="ops-db-1",
        workflow_id="procurement",
        department="finance",
        status="AWAITING_APPROVAL",
        risk_level="HIGH",
        risk_reasons=["Amount exceeds threshold"],
        approver_role="FINANCE_MANAGER",
        request={"amount": 150000.0},
        latency_ms=20.0,
    )
    tracker_before.record_failure(workflow_id="it_change", department="it")
    tracker_before.record_run_resume(
        run_id="ops-db-1",
        workflow_id="procurement",
        department="finance",
        status="REJECTED",
        approved=False,
        reviewer="mgr-1",
        comment="Rejected",
        latency_ms=10.0,
    )

    tracker_after = OpsTracker(session_factory)
    metrics = tracker_after.get_metrics(gateway, override_threshold=0.25)

    assert metrics["total_runs"] == 1
    assert metrics["failures"] == 1
    assert metrics["reviewed_runs"] == 1
    assert metrics["human_overrides"] == 1
    assert metrics["override_rate"] == 1.0
    assert metrics["avg_latency_ms"] == 15.0
    assert metrics["runs_by_workflow"] == {"procurement": 1}
    assert any(a["code"] == "OVERRIDE_RATE_HIGH" for a in metrics["alerts"])


def test_get_workflows_returns_dynamic_details(tmp_path: Path) -> None:
    """GET /workflows returns backward-compatible IDs plus dynamic input_fields metadata."""
    client = _build_client(tmp_path)
    fin_headers = _dev_auth(client, "fin-1", "FINANCE", "finance")

    resp = client.get("/workflows", headers=fin_headers)
    assert resp.status_code == 200
    data = resp.json()

    assert set(data["workflows"]) >= {"procurement", "it_change", "ops_vendor_order"}
    by_id = {item["workflow_id"]: item for item in data["details"]}

    ops_fields = {f["name"]: f for f in by_id["ops_vendor_order"]["input_fields"]}
    assert set(ops_fields.keys()) == {"vendor_id", "amount", "description"}
    assert ops_fields["amount"]["field_type"] == "number"
    assert "OPS" not in ops_fields

    it_fields = {f["name"]: f for f in by_id["it_change"]["input_fields"]}
    assert set(it_fields.keys()) == {"service_name", "description"}
