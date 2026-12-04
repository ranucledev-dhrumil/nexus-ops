# NexusOps — Governed Enterprise AI Hub

NexusOps is a governed procurement and IT-change automation hub built on two complementary layers:

1. **AI Engineering Platform (`core/`)**: Reusable engine providing a multi-model LLM gateway (LiteLLM + NVIDIA NIM) with fallback, department budgets, and PII masking; role-tagged hybrid RAG (`pgvector` + keyword RRF + reranking); Langfuse span tracing; a configurable LangGraph workflow engine with durable checkpointing and human-approval interrupts; FastMCP client tooling; and a threshold-based evaluation suite.
2. **Enterprise AI Transformation Services (`services/`)**: Two business workflows (**Procurement** and **IT Change Management**) running on the same `WorkflowEngine` via YAML config, a mock legacy ERP wrapped by FastMCP adapters without modifying legacy tables, JWT/OIDC RBAC and PII-masked audit logging, and a FastAPI governance API with Ops metrics and override-rate alerts.

---

## Repository Layout

| Directory | Purpose |
| --- | --- |
| `core/` | Platform core library (config, LLM gateway, PII masking, hybrid RAG, tracing, MCP client, LangGraph workflow engine, evals). Never imports `services/`. |
| `services/` | Enterprise applications: `legacy_erp/`, `mcp_servers/`, `workflows/` (`procurement.yaml`, `it_change.yaml`), `governance/` (JWT/OIDC RBAC, `AuditLogger`, `OpsTracker`), and `api/` (FastAPI). |
| `web/` | React 18 + Vite + TypeScript + Tailwind CSS UI (Workflows & Approvals, Ops Dashboard, Governance & Audit). |
| `infra/` | Dockerfiles, `nginx.conf`, LiteLLM config, `docker-compose.dev.yml`, full-stack `docker-compose.yml`, Keycloak realm (`keycloak/nexusops-realm.json`), and AWS Terraform templates (`aws/`). |
| `docs/` | Architecture blueprint (`docs/BLUEPRINT.md`) and build status (`docs/STATUS.md`). |
| `tests/` | Offline unit, boundary, governance, dual-workflow, API, and packaging/HCL tests. |
| `reference/` | Read-only original prototype (`chat-with-docs/`). |

---

## Prerequisites

- **Python 3.12+** and **`uv`** (can be invoked as `python -m uv`)
- **Node.js 20+** and **npm** (for `web/`)
- **Docker Desktop** (for containerized local dev or full-stack Compose)
- **NVIDIA NIM API key** (required only for live LLM/embedding calls; all automated tests run offline)

---

## Quick Start — Option 1: One-Command Docker Compose (Full Stack)

1. *(Optional, required only for live LLM calls)* Copy the environment template and set your `LLM_PROVIDER_API_KEY`:
   ```bash
   cp .env.example .env
   ```
2. Build and start all services in the background (`web`, `api`, `keycloak`, `litellm`, plus `postgres` and `erp_postgres` isolated on `private_net` with no host ports exposed).
   - **With `.env`:**
     ```bash
     docker compose --env-file .env -f infra/docker-compose.yml up -d --build
     ```
   - **Without `.env` (uses built-in defaults / offline fallback):**
     ```bash
     docker compose -f infra/docker-compose.yml up -d --build
     ```
   *(Note: `api` and `web` wait ~45–60s for `litellm` to pass its startup healthcheck before becoming `Up`.)*
3. Open the services:
   - **Web Dashboard:** `http://localhost:3001`
   - **FastAPI Governance API:** `http://localhost:8000/docs`
   - **Keycloak SSO:** `http://localhost:8080` (realm `nexusops`)

---

## Quick Start — Option 2: Local Dev Mode (Backend + Frontend)

1. Copy `.env.example` to `.env` and set `LLM_PROVIDER_API_KEY`:
   ```bash
   cp .env.example .env
   ```
2. Start the dev infrastructure (`postgres` on `5434`, `erp_postgres` on `5433`, `litellm` on `4000`):
   ```bash
   docker compose --env-file .env -f infra/docker-compose.dev.yml up -d
   ```
3. Install Python dependencies and start the FastAPI backend (set `NEXUSOPS_AUTO_BOOTSTRAP=true` on first run to initialize schemas and seed the legacy ERP):
   ```bash
   python -m uv sync
   NEXUSOPS_AUTO_BOOTSTRAP=true python -m uv run uvicorn services.api.main:app --reload --port 8000
   ```
   *(On Windows PowerShell: `$env:NEXUSOPS_AUTO_BOOTSTRAP="true"; python -m uv run uvicorn services.api.main:app --reload --port 8000`)*
4. In a second terminal, install and start the Vite frontend:
   ```bash
   cd web
   npm install
   npm run dev
   ```
   Open `http://localhost:5173`.

---

## Managing Containers (Stop, Reset & Restart)

- **Stop containers (keeps database data):**
  - Full stack (with or without `--env-file .env`):
    ```bash
    docker compose -f infra/docker-compose.yml down
    ```
  - Dev infra:
    ```bash
    docker compose -f infra/docker-compose.dev.yml down
    ```
- **Completely delete containers + volumes and start fresh:**
  - Full stack (with `.env` / without `.env`):
    ```bash
    docker compose --env-file .env -f infra/docker-compose.yml down -v && docker compose --env-file .env -f infra/docker-compose.yml up -d --build
    docker compose -f infra/docker-compose.yml down -v && docker compose -f infra/docker-compose.yml up -d --build
    ```
  - Dev infra:
    ```bash
    docker compose -f infra/docker-compose.dev.yml down -v && docker compose -f infra/docker-compose.dev.yml up -d
    ```
- **Detached mode & logs:**
  - `-d` runs containers in the background so your terminal stays free.
  - Check container status: `docker compose -f infra/docker-compose.yml ps`
  - Tail live API logs: `docker compose -f infra/docker-compose.yml logs -f api`

---

## Verifying the Demo Flows

In the Web Dashboard (`http://localhost:3001` or `http://localhost:5173`), use the header **Persona** switcher (`POST /auth/dev-token` in dev mode):

1. **Reuse:** Run **Preset: High-Value Quote + PII** (`procurement`) and **Preset: Critical IT Change** (`it_change`) — both execute on the same `WorkflowEngine` driven solely by YAML config.
2. **Modernization:** Approve a procurement run as `FINANCE_MANAGER`; the MCP adapter writes a `DRFT` row into `PO_LEDGER` in the separate `legacy_erp` database.
3. **Governance:** View **Governance & Audit** to see bank account numbers masked as `[REDACTED:BANK_ACCOUNT]`. Switch to `GUEST` and verify restricted `finance` RAG queries return `0` chunks and workflow/audit/ops actions are blocked (`403`).
4. **Approval:** Start a high-value quote as `FINANCE`, switch to `FINANCE_MANAGER`, and click **Approve** or **Reject** under **Pending Approvals** to resume the paused LangGraph run.
5. **Operations:** Reject an escalated run to exceed `OVERRIDE_ALERT_THRESHOLD` (`0.25`) and view the `OVERRIDE_RATE_HIGH` alert banner and department spend in the **Ops Dashboard**.

---

## Running Tests & Linting (Offline)

```bash
python -m uv run ruff check .
python -m uv run pytest -v
cd web && npm run typecheck && npm run build
```

---

## AWS Deployment Path

See [infra/aws/README.md](infra/aws/README.md) for Terraform validation (`terraform init -backend=false && terraform validate`) and AWS provisioning (VPC, ECS Fargate, private RDS PostgreSQL instances, Secrets Manager, and ALB).
