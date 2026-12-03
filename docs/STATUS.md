# NexusOps Status

- **Current Phase:** Phase 2, Step 1 (Mock legacy ERP database schema, seed data, and Python legacy ERP service)
- **Branches:** `main`, `phase-1` (`60bf2cb`, ready to merge into `main`)
- **Completed:**
  - Phase 0 Step 1: Git initialized, `.gitignore` + `pyproject.toml` (`uv`, Python 3.12, `ruff`, `pytest`), `core/` and `services/` scaffolded with import-boundary tests.
  - Phase 1 Step 1 (`9ebadf1`): `core/config.py`, `.env.example`, `infra/litellm_config.yaml`, `infra/docker-compose.dev.yml`, `tests/test_config.py`.
  - Phase 1 Step 2 (`f790571`): `core/gateway.py` (tier routing, fallback, department budgets) and `core/tracing.py` (Langfuse wrapper + local spans).
  - Phase 1 Step 3 (`7abe232`): `core/db.py`, `core/models.py`, Alembic pgvector migration, `core/rag.py` (hybrid RRF + role isolation).
  - Phase 1 Step 4 (`60bf2cb`): `core/evals.py`, `tests/golden_dataset.json`, `tests/test_evals.py`, `.github/workflows/ci.yml`.
- **Decided Stack:** Python 3.12, `uv`, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, PostgreSQL + pgvector, separate mock legacy ERP DB (separate Postgres container + Python service with legacy-style tables `VENDOR_MASTER`, `PO_LEDGER`, status codes, string dates, no FKs, reachable only by MCP adapter), React 18 + Vite + TS + Tailwind, LangGraph, LiteLLM gateway (NVIDIA NIM), Langfuse (observability), FastMCP, Presidio/regex PII masking, Keycloak SSO (later), Docker Compose (dev in Phases 1–2, full packaging in Phase 6) then AWS.
- **Open Decisions:** Cloud scope for PoC (Phase 6).
