"""PII-masked audit logger persisting governance events to AuditLog."""

from __future__ import annotations

from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.orm import Session, sessionmaker

from core.models import AuditLog
from core.pii import mask_payload


class AuditLogger:
    """Persists and queries PII-masked audit log events."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def record_event(
        self,
        *,
        run_id: str,
        workflow_id: str,
        actor_sub: str,
        actor_role: str,
        department: str,
        action: str,
        status: str,
        payload: dict[str, Any] | None = None,
    ) -> int:
        """Mask payload PII and insert a new AuditLog row."""
        masked = mask_payload(payload or {})
        row = AuditLog(
            run_id=run_id,
            workflow_id=workflow_id,
            actor_sub=actor_sub,
            actor_role=actor_role,
            department=department,
            action=action,
            status=status,
            payload_json=masked,
        )
        with self._session_factory() as session:
            session.add(row)
            session.commit()
            return row.id

    def list_events(self, limit: int = 50) -> list[dict[str, Any]]:
        """Return recent audit log entries ordered newest first."""
        with self._session_factory() as session:
            stmt = select(AuditLog).order_by(desc(AuditLog.id)).limit(limit)
            rows = session.scalars(stmt).all()
            return [
                {
                    "id": row.id,
                    "run_id": row.run_id,
                    "workflow_id": row.workflow_id,
                    "actor_sub": row.actor_sub,
                    "actor_role": row.actor_role,
                    "department": row.department,
                    "action": row.action,
                    "status": row.status,
                    "payload_json": row.payload_json,
                    "created_at": row.created_at.isoformat(),
                }
                for row in rows
            ]
