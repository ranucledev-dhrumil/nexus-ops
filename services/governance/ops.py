"""Operational metrics, pending approval tracking, and override-rate alert evaluation."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from core.gateway import LLMGateway
from core.models import OpsEvent, PendingApproval
from core.pii import mask_payload


class OpsTracker:
    """Tracks workflow runs, pending approvals, and metrics (DB-backed when configured)."""

    def __init__(self, session_factory: sessionmaker[Session] | None = None) -> None:
        self._session_factory = session_factory
        self._pending: dict[str, dict[str, Any]] = {}
        self._total_runs: int = 0
        self._failures: int = 0
        self._latencies_ms: list[float] = []
        self._reviewed_runs: int = 0
        self._human_overrides: int = 0
        self._runs_by_workflow: dict[str, int] = {}

    def record_run_start(
        self,
        *,
        run_id: str,
        workflow_id: str,
        department: str,
        status: str,
        risk_level: str | None,
        risk_reasons: list[str],
        approver_role: str,
        request: dict[str, Any],
        latency_ms: float,
    ) -> None:
        """Record a workflow start execution and persist pending approvals if paused."""
        if self._session_factory is not None:
            with self._session_factory() as session:
                session.add(
                    OpsEvent(
                        run_id=run_id,
                        workflow_id=workflow_id,
                        department=department,
                        event_type="start",
                        approved=None,
                        latency_ms=latency_ms,
                    )
                )
                if status == "AWAITING_APPROVAL":
                    masked_request = mask_payload(request)
                    resolved_risk = risk_level or "HIGH"
                    reasons_copy = list(risk_reasons)
                    existing = session.get(PendingApproval, run_id)
                    if existing is None:
                        session.add(
                            PendingApproval(
                                run_id=run_id,
                                workflow_id=workflow_id,
                                department=department,
                                status=status,
                                risk_level=resolved_risk,
                                risk_reasons=reasons_copy,
                                approver_role=approver_role,
                                request_json=masked_request,
                            )
                        )
                    else:
                        existing.workflow_id = workflow_id
                        existing.department = department
                        existing.status = status
                        existing.risk_level = resolved_risk
                        existing.risk_reasons = reasons_copy
                        existing.approver_role = approver_role
                        existing.request_json = masked_request
                session.commit()
            return

        self._total_runs += 1
        self._runs_by_workflow[workflow_id] = self._runs_by_workflow.get(workflow_id, 0) + 1
        self._latencies_ms.append(latency_ms)

        if status == "AWAITING_APPROVAL":
            self._pending[run_id] = {
                "run_id": run_id,
                "workflow_id": workflow_id,
                "department": department,
                "status": status,
                "risk_level": risk_level or "HIGH",
                "risk_reasons": list(risk_reasons),
                "approver_role": approver_role,
                "request": mask_payload(request),
                "created_at": datetime.now(UTC).isoformat(),
            }

    def record_run_resume(
        self,
        *,
        run_id: str,
        workflow_id: str,
        department: str,
        status: str,
        approved: bool,
        reviewer: str,
        comment: str,
        latency_ms: float,
    ) -> None:
        """Remove a resumed run from pending approvals and persist resume telemetry."""
        _ = (status, reviewer, comment)
        if self._session_factory is not None:
            with self._session_factory() as session:
                session.add(
                    OpsEvent(
                        run_id=run_id,
                        workflow_id=workflow_id,
                        department=department,
                        event_type="resume",
                        approved=approved,
                        latency_ms=latency_ms,
                    )
                )
                row = session.get(PendingApproval, run_id)
                if row is not None:
                    session.delete(row)
                session.commit()
            return

        self._latencies_ms.append(latency_ms)
        self._reviewed_runs += 1
        if not approved:
            self._human_overrides += 1
        self._pending.pop(run_id, None)

    def record_failure(self, *, workflow_id: str, department: str) -> None:
        """Record a failure or blocked execution event."""
        if self._session_factory is not None:
            with self._session_factory() as session:
                session.add(
                    OpsEvent(
                        run_id="failure",
                        workflow_id=workflow_id,
                        department=department,
                        event_type="failure",
                        approved=None,
                        latency_ms=0.0,
                    )
                )
                session.commit()
            return

        self._failures += 1

    def list_pending_approvals(self) -> list[dict[str, Any]]:
        """Return all currently paused AWAITING_APPROVAL runs."""
        if self._session_factory is not None:
            with self._session_factory() as session:
                stmt = select(PendingApproval).order_by(PendingApproval.created_at)
                rows = session.scalars(stmt).all()
                return [
                    {
                        "run_id": row.run_id,
                        "workflow_id": row.workflow_id,
                        "department": row.department,
                        "status": row.status,
                        "risk_level": row.risk_level,
                        "risk_reasons": list(row.risk_reasons),
                        "approver_role": row.approver_role,
                        "request": dict(row.request_json),
                        "created_at": row.created_at.isoformat(),
                    }
                    for row in rows
                ]
        return list(self._pending.values())

    def get_metrics(
        self,
        gateway: LLMGateway,
        override_threshold: float,
    ) -> dict[str, Any]:
        """Compute current Ops metrics, spend breakdown, and override-rate alerts."""
        if self._session_factory is not None:
            with self._session_factory() as session:
                events = session.scalars(select(OpsEvent)).all()
            total_runs = 0
            failures = 0
            latencies_ms: list[float] = []
            reviewed_runs = 0
            human_overrides = 0
            runs_by_workflow: dict[str, int] = {}

            for ev in events:
                if ev.event_type == "start":
                    total_runs += 1
                    runs_by_workflow[ev.workflow_id] = (
                        runs_by_workflow.get(ev.workflow_id, 0) + 1
                    )
                    latencies_ms.append(ev.latency_ms)
                elif ev.event_type == "resume":
                    reviewed_runs += 1
                    if ev.approved is False:
                        human_overrides += 1
                    latencies_ms.append(ev.latency_ms)
                elif ev.event_type == "failure":
                    failures += 1
        else:
            total_runs = self._total_runs
            failures = self._failures
            latencies_ms = self._latencies_ms
            reviewed_runs = self._reviewed_runs
            human_overrides = self._human_overrides
            runs_by_workflow = dict(self._runs_by_workflow)

        avg_latency = sum(latencies_ms) / len(latencies_ms) if latencies_ms else 0.0
        override_rate = human_overrides / reviewed_runs if reviewed_runs > 0 else 0.0

        alerts: list[dict[str, Any]] = []
        if reviewed_runs > 0 and override_rate > override_threshold:
            alerts.append(
                {
                    "code": "OVERRIDE_RATE_HIGH",
                    "severity": "warning",
                    "message": (
                        f"Human override rate {override_rate:.0%} exceeds threshold "
                        f"{override_threshold:.0%}."
                    ),
                    "override_rate": override_rate,
                    "threshold": override_threshold,
                }
            )

        return {
            "total_runs": total_runs,
            "pending_approvals": len(self.list_pending_approvals()),
            "failures": failures,
            "avg_latency_ms": round(avg_latency, 2),
            "reviewed_runs": reviewed_runs,
            "human_overrides": human_overrides,
            "override_rate": round(override_rate, 4),
            "override_threshold": override_threshold,
            "spend_by_department": gateway.all_department_spend(),
            "runs_by_workflow": runs_by_workflow,
            "alerts": alerts,
        }
