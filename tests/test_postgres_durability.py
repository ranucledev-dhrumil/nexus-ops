"""Postgres-backed durability test (skips cleanly if Postgres is unreachable)."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import psycopg
import pytest
from sqlalchemy import create_engine, delete, text

from core.config import Settings, get_settings
from core.db import Base, create_db_engine, get_session_factory
from core.gateway import LLMGateway
from core.mcp_client import MCPToolClient
from core.models import DocumentChunk, OpsEvent
from core.rag import ChunkRecord, HybridRetriever, InMemoryChunkStore, PgVectorChunkStore
from core.workflow_engine import create_checkpointer, to_psycopg_conninfo
from services.governance import OpsTracker
from services.legacy_erp import LegacyERPService, seed_legacy_erp
from services.legacy_erp.db import get_erp_session_factory
from services.legacy_erp.models import ERPBase
from services.mcp_servers import create_erp_mcp, create_it_change_mcp
from services.workflows import WorkflowRunner


class _FakeOpenAIClient:
    def __init__(self) -> None:
        self.chat = SimpleNamespace(completions=self)
        self.embeddings = self

    def create(self, *, model: str, **kwargs):
        if "input" in kwargs:
            texts: list[str] = kwargs["input"]
            return SimpleNamespace(
                data=[
                    SimpleNamespace(embedding=[1.0, 0.5, 0.2] + [0.0] * 1021)
                    for _ in texts
                ],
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


def _get_reachable_postgres_url() -> str:
    url = os.getenv("TEST_POSTGRES_URL") or get_settings().database_url
    try:
        with psycopg.connect(to_psycopg_conninfo(url), connect_timeout=2):
            pass
    except Exception as exc:
        pytest.skip(f"PostgreSQL not reachable for durability test: {exc}")
    return url


def test_postgres_checkpointer_and_pending_approvals_survive_restart(tmp_path: Path) -> None:
    """Paused run and pending_approvals row survive brand-new engine + tracker instances."""
    db_url = _get_reachable_postgres_url()
    pg_engine = create_db_engine(db_url)
    with pg_engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(pg_engine)
    session_factory = get_session_factory(pg_engine)

    erp_engine = create_engine(f"sqlite:///{tmp_path / 'erp.db'}")
    ERPBase.metadata.create_all(erp_engine)
    erp_session_factory = get_erp_session_factory(erp_engine)
    with erp_session_factory() as session:
        seed_legacy_erp(session)
    erp_service = LegacyERPService(erp_session_factory)

    settings = Settings(_env_file=None, database_url=db_url)
    gateway = LLMGateway(settings=settings, client=_FakeOpenAIClient())
    retriever = HybridRetriever(gateway=gateway, store=InMemoryChunkStore())
    mcp_clients = {
        "erp": MCPToolClient(create_erp_mcp(erp_service)),
        "it_change": MCPToolClient(create_it_change_mcp()),
    }

    run_id = f"pg-durability-{uuid4().hex[:8]}"

    runner1 = WorkflowRunner(
        retriever=retriever,
        gateway=gateway,
        mcp_clients=mcp_clients,
        checkpointer=create_checkpointer("postgres", database_url=db_url),
    )
    runner1.seed_policies()
    tracker1 = OpsTracker(session_factory)

    paused = runner1.start(
        "procurement",
        run_id,
        role="FINANCE",
        request={
            "vendor_id": "VND-1001",
            "erp_dept": "FIN",
            "amount": 150000.0,
            "description": "Postgres durability turbine",
        },
    )
    assert paused["status"] == "AWAITING_APPROVAL"
    tracker1.record_run_start(
        run_id=run_id,
        workflow_id="procurement",
        department="finance",
        status=paused["status"],
        risk_level=paused.get("risk_level"),
        risk_reasons=list(paused.get("risk_reasons", [])),
        approver_role="FINANCE_MANAGER",
        request={"vendor_id": "VND-1001", "amount": 150000.0},
        latency_ms=10.0,
    )

    # Simulate container restart with brand-new runner, checkpointer, and tracker.
    runner2 = WorkflowRunner(
        retriever=retriever,
        gateway=gateway,
        mcp_clients=mcp_clients,
        checkpointer=create_checkpointer("postgres", database_url=db_url),
    )
    tracker2 = OpsTracker(session_factory)
    assert any(item["run_id"] == run_id for item in tracker2.list_pending_approvals())

    resumed = runner2.resume(
        "procurement",
        run_id,
        approved=True,
        reviewer="FIN_MGR",
        comment="Resumed after Postgres restart",
    )
    assert resumed["status"] == "COMPLETED"
    tracker2.record_run_resume(
        run_id=run_id,
        workflow_id="procurement",
        department="finance",
        status=resumed["status"],
        approved=True,
        reviewer="FIN_MGR",
        comment="Resumed after Postgres restart",
        latency_ms=5.0,
    )
    assert not any(item["run_id"] == run_id for item in tracker2.list_pending_approvals())


def test_pgvector_store_role_isolation_in_postgres() -> None:
    """PgVectorChunkStore enforces JSONB @> role isolation in real PostgreSQL."""
    db_url = _get_reachable_postgres_url()
    pg_engine = create_db_engine(db_url)
    with pg_engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(pg_engine)
    session_factory = get_session_factory(pg_engine)

    tag = f"pg-role-test-{uuid4().hex[:8]}"
    store = PgVectorChunkStore(session_factory)
    gateway = LLMGateway(
        settings=Settings(_env_file=None, database_url=db_url),
        client=_FakeOpenAIClient(),
    )
    retriever = HybridRetriever(gateway=gateway, store=store)

    inserted_ids = store.add_chunks(
        [
            ChunkRecord(
                source=f"{tag}-fin.md",
                department="finance",
                allowed_roles=["FINANCE", "ADMIN"],
                chunk_index=0,
                section="Restricted",
                content=f"Confidential {tag} procurement threshold policy.",
                embedding=[1.0] + [0.0] * 1023,
            ),
            ChunkRecord(
                source=f"{tag}-pub.md",
                department="general",
                allowed_roles=["*"],
                chunk_index=0,
                section="Public",
                content=f"General {tag} procurement guidelines.",
                embedding=[0.5] + [0.0] * 1023,
            ),
        ]
    )

    try:
        guest_hits = retriever.retrieve(tag, role="GUEST", department="finance")
        finance_hits = retriever.retrieve(tag, role="FINANCE", department="finance")

        assert guest_hits == []
        assert len(finance_hits) == 1
        assert f"Confidential {tag}" in finance_hits[0].content
    finally:
        with session_factory() as session:
            session.execute(delete(DocumentChunk).where(DocumentChunk.id.in_(inserted_ids)))
            session.commit()


def test_ops_metrics_survive_restart_in_postgres() -> None:
    """OpsEvent rows persist across brand-new OpsTracker instances in real PostgreSQL."""
    db_url = _get_reachable_postgres_url()
    pg_engine = create_db_engine(db_url)
    with pg_engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(pg_engine)
    session_factory = get_session_factory(pg_engine)

    run_id = f"pg-ops-{uuid4().hex[:8]}"
    gateway = LLMGateway(
        settings=Settings(_env_file=None, database_url=db_url),
        client=_FakeOpenAIClient(),
    )

    try:
        tracker1 = OpsTracker(session_factory)
        tracker1.record_run_start(
            run_id=run_id,
            workflow_id="procurement",
            department="finance",
            status="AWAITING_APPROVAL",
            risk_level="HIGH",
            risk_reasons=["Amount exceeds threshold"],
            approver_role="FINANCE_MANAGER",
            request={"amount": 150000.0},
            latency_ms=12.0,
        )
        tracker1.record_run_resume(
            run_id=run_id,
            workflow_id="procurement",
            department="finance",
            status="REJECTED",
            approved=False,
            reviewer="FIN_MGR",
            comment="Rejected in Postgres ops test",
            latency_ms=8.0,
        )

        tracker2 = OpsTracker(session_factory)
        metrics = tracker2.get_metrics(gateway, override_threshold=0.25)
        assert metrics["total_runs"] >= 1
        assert metrics["reviewed_runs"] >= 1
        assert metrics["human_overrides"] >= 1
        assert any(a["code"] == "OVERRIDE_RATE_HIGH" for a in metrics["alerts"])
    finally:
        with session_factory() as session:
            session.execute(delete(OpsEvent).where(OpsEvent.run_id == run_id))
            session.commit()
