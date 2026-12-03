# NexusOps Status

- **Current Phase:** All Phases (0–6) Complete
- **Branches:** `main` (ready for `phase-6` merge)
- **Completed:**
  - Phase 0 (`016a132`): Git initialized, `.gitignore`, `pyproject.toml`, `core/` and `services/` scaffolded with boundary tests.
  - Phase 1 (`9ebadf1`..`60bf2cb`): `core/config.py`, `core/gateway.py`, `core/tracing.py` (Langfuse), `core/db.py`, `core/models.py`, Alembic pgvector migration, `core/rag.py`, `core/evals.py`, `.github/workflows/ci.yml`.
  - Phase 2 (`01bf769`, `ae27a1a`): `services/legacy_erp/` and `services/mcp_servers/` (`erp_mcp.py`, `it_change_mcp.py`) + `core/mcp_client.py`.
  - Phase 3 (`9da929f`, `e86c89f`): `core/workflow_config.py`, `core/workflow_engine.py`, `services/workflows/` (`procurement.yaml`, `it_change.yaml`, policies, `WorkflowRunner`).
  - Phase 4 (`8cdad59`, `7828d0d`): `core/pii.py`, `services/governance/` (JWT RBAC, `AuditLogger`), `services/api/app.py`.
  - Phase 5 (`400398a`, `bd4b55d`): `OpsTracker`, `/approvals/pending`, `/ops/metrics` with `OVERRIDE_RATE_HIGH` alert, `/auth/dev-token`, and React/Vite/TS/Tailwind dashboards in `web/`.
  - Phase 6 (`5425233`, `2d6ca19`): Full-stack `infra/docker-compose.yml` (private internal DB network, Keycloak realm + OIDC/JWKS auth, API/Web Dockerfiles) and offline-validated Terraform templates in `infra/aws/`.
- **Decided Stack:** Python 3.12, `uv`, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, PostgreSQL + pgvector, separate mock legacy ERP DB, React 18 + Vite + TS + Tailwind, LangGraph, LiteLLM gateway (NVIDIA NIM), Langfuse, FastMCP, regex PII masking, JWT/Keycloak SSO, Docker Compose + AWS Terraform (Option B).
- **Open Decisions:** None.
