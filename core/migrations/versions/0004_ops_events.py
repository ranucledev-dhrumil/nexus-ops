"""Add ops_events table for durable Ops metrics.

Revision ID: 0004_ops_events
Revises: 0003_pending_approvals
Create Date: 2026-12-04
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_ops_events"
down_revision: str | Sequence[str] | None = "0003_pending_approvals"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ops_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.String(length=128), nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("department", sa.String(length=128), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("approved", sa.Boolean(), nullable=True),
        sa.Column("latency_ms", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_ops_events_run_id"), "ops_events", ["run_id"], unique=False)
    op.create_index(op.f("ix_ops_events_workflow_id"), "ops_events", ["workflow_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_ops_events_workflow_id"), table_name="ops_events")
    op.drop_index(op.f("ix_ops_events_run_id"), table_name="ops_events")
    op.drop_table("ops_events")
