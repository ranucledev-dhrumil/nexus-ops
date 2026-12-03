# NexusOps Status

- **Current Phase:** Phase 6, Step 1 (Full-stack Docker Compose, private internal network, Keycloak SSO)
- **Branches:** `main`, `phase-5` (`bd4b55d`, merged into `main`)
- **Completed:**
  - Phase 0 (`016a132`): Git initialized, `.gitignore`, `pyproject.toml`, `core/` and `services/` scaffolded with boundary tests.
  - Phase 1 (`9ebadf1`..`60bf2cb`): `core/config.py`, `core/gateway.py`, `core/tracing.py` (Langfuse), `core/db.py`, `core/models.py`, Alembic pgvector migration, `core/rag.py`, `core/evals.py`, `.github/workflows/ci.yml`.
  - Phase 2 (`01bf769`, `ae27a1a`): `services/legacy_erp/` and `services/mcp_servers/` (`erp_mcp.py`, `it_change_mcp.py`) + `core/mcp_client.py`.
  - Phase 3 (`9da929f`, `e86c89f`): `core/workflow_config.py`, `core/workflow_engine.py`, `services/workflows/` (`procurement.yaml`, `it_change.yaml`, policies, `WorkflowRunner`).
  - Phase 4 (`8cdad59`, `7828d0d`): `core/pii.py`, `services/governance/` (JWT RBAC, `AuditLogger`), `services/api/app.py`.
  - Phase 5 (`400398a`, `bd4b55d`): `OpsTracker`, `/approvals/pending`, `/ops/metrics` with `OVERRIDE_RATE_HIGH` alert, `/auth/dev-token`, and React/Vite/TS/Tailwind dashboards in `web/`.
- **Decided Stack:** Python 3.12, `uv`, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, PostgreSQL + pgvector, separate mock legacy ERP DB, React 18 + Vite + TS + Tailwind, LangGraph, LiteLLM gateway (NVIDIA NIM), Langfuse, FastMCP, regex PII masking, JWT role claims, Keycloak SSO, Cloud scope Option B (one-command Docker Compose full stack + offline-validated AWS templates in `infra/aws/`).
- **Open Decisions:** AWS IaC tool for Phase 6 Step 2 (`Terraform` vs `AWS CDK`).
