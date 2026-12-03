"""ASGI entrypoint for containerized NexusOps API execution."""

from __future__ import annotations

from sqlalchemy import text

from core.config import get_settings
from core.db import Base, create_db_engine
from services.api.app import create_app
from services.legacy_erp import seed_legacy_erp
from services.legacy_erp.db import create_erp_engine, get_erp_session_factory
from services.legacy_erp.models import ERPBase


def bootstrap_databases() -> None:
    """Create platform and legacy ERP tables and seed baseline ERP records idempotently."""
    settings = get_settings()
    engine = create_db_engine(settings.database_url)
    with engine.begin() as conn:
        if engine.dialect.name == "postgresql":
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(engine)

    erp_engine = create_erp_engine()
    ERPBase.metadata.create_all(erp_engine)
    erp_session_factory = get_erp_session_factory(erp_engine)
    with erp_session_factory() as session:
        seed_legacy_erp(session)


app = create_app()


@app.on_event("startup")
def _on_startup() -> None:
    if get_settings().nexusops_auto_bootstrap:
        bootstrap_databases()
