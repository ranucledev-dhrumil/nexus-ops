"""Operational metrics, pending approval tracking, and override-rate alert evaluation."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from core.gateway import LLMGateway
from core.pii import mask_payload


class OpsTracker:
    """Tracks workflow runs, pending approvals, latency, failures, and override alerts."""

    def __init__(self) -> None:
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
        """Record a workflow start execution and queue pending approvals if paused."""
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
        """Remove a resumed run from pending approvals and update override metrics."""
        _ = (workflow_id, department, status, reviewer, comment)
        self._pending.pop(run_id, None)
        self._latencies_ms.append(latency_ms)
        self._reviewed_runs += 1
        if not approved:
            self._human_overrides += 1

    def record_failure(self, *, workflow_id: str, department: str) -> None:
        """Increment failure/blocked counter."""
        _ = (workflow_id, department)
        self._failures += 1

    def list_pending_approvals(self) -> list[dict[str, Any]]:
        """Return all currently paused AWAITING_APPROVAL runs."""
        return list(self._pending.values())

    def get_metrics(
        self,
        gateway: LLMGateway,
        override_threshold: float,
    ) -> dict[str, Any]:
        """Compute current Ops metrics, spend breakdown, and override-rate alerts."""
        avg_latency = (
            sum(self._latencies_ms) / len(self._latencies_ms)
            if self._latencies_ms
            else 0.0
        )
        override_rate = (
            self._human_overrides / self._reviewed_runs if self._reviewed_runs > 0 else 0.0
        )

        alerts: list[dict[str, Any]] = []
        if self._reviewed_runs > 0 and override_rate > override_threshold:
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
            "total_runs": self._total_runs,
            "pending_approvals": len(self._pending),
            "failures": self._failures,
            "avg_latency_ms": round(avg_latency, 2),
            "reviewed_runs": self._reviewed_runs,
            "human_overrides": self._human_overrides,
            "override_rate": round(override_rate, 4),
            "override_threshold": override_threshold,
            "spend_by_department": gateway.all_department_spend(),
            "runs_by_workflow": dict(self._runs_by_workflow),
            "alerts": alerts,
        }
