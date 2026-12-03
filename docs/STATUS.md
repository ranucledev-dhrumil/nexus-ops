# NexusOps Status

- **Current Phase:** Phase 3, Step 1 (Configurable LangGraph workflow engine & durable checkpointer)
- **Branches:** `main`, `phase-2` (`ae27a1a`, ready to merge into `main`)
- **Completed:**
  - Phase 0 Step 1 (`016a132`): Git initialized, `.gitignore`, `pyproject.toml`, `core/` and `services/` scaffolded with boundary tests.
  - Phase 1 (`9ebadf1`..`60bf2cb`): `core/config.py`, `core/gateway.py`, `core/tracing.py` (Langfuse), `core/db.py`, `core/models.py`, Alembic pgvector migration, `core/rag.py`, `core/evals.py`, `.github/workflows/ci.yml`.
  - Phase 2 (`01bf769`, `ae27a1a`): `services/legacy_erp/` (separate Postgres container, legacy-style tables with no FKs, seed, service) and `services/mcp_servers/` (`erp_mcp.py`, `it_change_mcp.py`) + `core/mcp_client.py`.
- **Decided Stack:** Python 3.12, `uv`, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, PostgreSQL + pgvector, separate mock legacy ERP DB (separate Postgres + Python service), React 18 + Vite + TS + Tailwind, LangGraph, LiteLLM gateway (NVIDIA NIM), Langfuse, FastMCP, Presidio/regex PII masking, Keycloak SSO (later), Docker Compose (dev in Phases 1–2, full packaging in Phase 6) then AWS.
- **Open Decisions:** Cloud scope for PoC (Phase 6).
