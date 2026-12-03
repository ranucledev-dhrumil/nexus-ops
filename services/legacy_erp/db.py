"""Database engine and session helpers for the mock legacy ERP."""

from __future__ import annotations

import os

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

DEFAULT_ERP_DATABASE_URL = "postgresql+psycopg://erp_user:erp_pass@localhost:5433/legacy_erp"


def create_erp_engine(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy engine for the legacy ERP database."""
    url = database_url or os.getenv("ERP_DATABASE_URL") or DEFAULT_ERP_DATABASE_URL
    return create_engine(url, pool_pre_ping=True)


def get_erp_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return a sessionmaker bound to the given legacy ERP engine."""
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
