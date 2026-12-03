# NexusOps Status

- **Current Phase:** Phase 1, Step 1 (Platform core: dev infra, LiteLLM config, and `core.config`)
- **Branches:** `main` (`3db732c`), `phase-0` (`016a132`, ready to merge into `main`)
- **Completed:**
  - Phase 0 Step 1: Git initialized, `.gitignore` + `pyproject.toml` (`uv`, Python 3.12, `ruff`, `pytest`), `core/` and `services/` scaffolded with import-boundary tests.
- **Decided Stack:** Python 3.12, `uv`, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, PostgreSQL + pgvector, separate mock legacy ERP DB, React 18 + Vite + TS + Tailwind, LangGraph, LiteLLM gateway (NVIDIA NIM), Langfuse (observability), FastMCP, Presidio/regex PII masking, Keycloak SSO (later), Docker Compose (dev in Phases 1–2, full packaging in Phase 6) then AWS.
- **Open Decisions:** Legacy ERP implementation (before Phase 2); Cloud scope for PoC (before Phase 6).
