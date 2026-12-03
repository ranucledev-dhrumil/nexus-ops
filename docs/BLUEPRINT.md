**NexusOps**

Governed Enterprise AI Hub: Build Blueprint

Internal team document  |  Version 0.1 (draft)  |  3 December 2026

# 1. Purpose

This document defines what we are going to build, how it satisfies the two capabilities in our charter, where the code stands today, and which decisions are still open. It is the single reference for the team before implementation starts.

Status of the technology stack: open decision. Section 8 lists what we have now and the direction we are planning, so the choice can be made with the facts in one place.

# 2. The charter in plain terms

We have been asked to build two complementary capabilities:

- **Capability 1, AI Engineering Platform.** The reusable engine: LangGraph, a multi-model LLM gateway, MCP, RAG, agent orchestration, observability and automated software testing.
- **Capability 2, Enterprise AI Transformation Services.** How we apply that engine to real business problems, through five pillars: reusable business workflow automation, application modernization, AI governance, cloud integration, and managed AI operations.

Think of Capability 1 as the factory and Capability 2 as delivering, hardening and running what the factory produces for a client. NexusOps is one project that demonstrates both, so each pillar has a visible demo we can pitch on its own.

# 3. What NexusOps is

NexusOps is a governed procurement and IT-change automation hub. Two business workflows run on one configurable engine. AI agents read company policy documents (RAG), look up records in a simulated legacy ERP (MCP), score the risk, pause for human approval when needed, and write an audit trail. Every model call passes through a gateway that masks sensitive data, enforces roles and tracks cost.

## Two layers

| **Layer** | **Folder** | **Contents** |
| --- | --- | --- |
| **Platform core (Capability 1)** | core/ | Gateway, RAG service, MCP tool servers, LangGraph template, tracing, evaluation suite. Reusable by any business app. |
| **Enterprise apps (Capability 2)** | services/ | The two workflows, the mock legacy ERP and its MCP adapter, governance rules, dashboards, deployment files. |

## The two demonstration workflows

- **Workflow A, Procurement.** A vendor quote PDF arrives. The agent checks it against procurement policy, checks vendor history in the legacy ERP, and flags price anomalies. Quotes above the approval threshold wait for a manager.
- **Workflow B, IT Change Management.** A developer submits a production deployment request. The agent checks security compliance documents and system dependencies, approves low-risk changes and escalates high-risk ones.

## Life of one request

1. **Intake.** A request or document arrives through the API.
1. **Policy check.** The agent retrieves only the policy chunks the caller's role may see.
1. **Legacy lookup.** The agent calls MCP tools to read from the legacy ERP.
1. **Risk score.** Rules and the model produce a risk rating with reasons.
1. **Approval.** High-value or high-risk items pause the workflow until a human approves or rejects.
1. **Execute and log.** The action is carried out (for example a draft order) and an audit record is written.

# 4. Where we are today

Source: AI_Engineering_Platform.zip. It is a working document Q&A prototype, roughly a Stage 1 to 2 slice of Capability 1. None of the five Capability 2 pillars exist yet.

| **Area** | **What exists** | **Gap versus NexusOps** |
| --- | --- | --- |
| **RAG** | Chroma store, markdown and text loading, header-aware chunking, distance cutoff for off-topic queries. | No hybrid search, reranking or PDF support. No tenant or role tags on chunks. |
| **LLM gateway** | LiteLLM wired in as an optional in-process switch. Default path calls NVIDIA directly. | Not a gateway service. No routing, fallback, budgets or PII masking. |
| **MCP** | One stdio server with one tool, search_docs. | No enterprise or legacy tools. |
| **Orchestration** | LangGraph agent with two nodes (agent and tools). | No checkpointer, query rewriting, chunk grading or approval pause. |
| **Observability** | LangSmith flags (off by default) and a Streamlit panel showing each search. | No per-workflow cost or latency tracking. |
| **Testing** | Seven pytest tests that call the live model and check resume content. | No golden dataset, scored evaluation or CI pipeline. |
| **Packaging** | Local virtual environment and Streamlit UI. | No containers, API service, auth or cloud setup. |

# 5. Capability 1: how NexusOps delivers each part

| **Component** | **Target in NexusOps** | **Done when** |
| --- | --- | --- |
| **Agent orchestration (LangGraph)** | One reusable graph template with a durable checkpointer, query rewriting, chunk grading and a human-approval interrupt. | Two workflows run on the same graph by swapping config. A paused run resumes after a service restart. |
| **Multi-model LLM gateway** | A gateway service routing simple tasks to a fast, cheaper model and policy reasoning to a stronger one, with fallback, budgets and PII masking. | Disabling the primary model still returns an answer. Spend per department is visible. |
| **MCP** | Typed tool servers for the legacy ERP (lookup_vendor, check_budget, create_draft_order) and for change requests (system dependencies). | The agent discovers tools dynamically and completes a read and a write against the legacy database. |
| **RAG** | Keyword plus vector retrieval with reranking, PDF ingestion, and department and role tags on every chunk. | A GUEST role querying FINANCE material receives zero restricted chunks. |
| **Observability** | Traces with separate spans for model call, retrieval and tool call, including token cost and latency. | One query shows all three spans and its cost in the trace view. |
| **Automated testing** | A golden question set, scored evaluation of faithfulness and hallucination, and a CI pipeline that fails on regression. | A deliberately broken prompt fails the pipeline. |

# 6. Capability 2: the five pillars

Each pillar is demonstrated separately so it can be pitched and sold on its own, even though the demos share the platform core.

| **Pillar** | **What we build** | **Demo** | **Client pain it answers** |
| --- | --- | --- | --- |
| **Reusable workflow automation** | One configurable workflow template, with a config file per business process. | Procurement and IT change run on the same engine; only config changes. | Every team automates differently and starts from zero. |
| **Application modernization** | A mock legacy ERP (legacy-style tables) wrapped by an MCP adapter, with no change to the legacy code. | Agent reads vendor history and writes a draft order into the legacy database. | Old systems cannot talk to new AI. |
| **AI governance** | PII masking, role-based access on retrieval and tools, audit log, human approval for high-stakes actions. | A prompt with a bank number shows masked in the audit view; a restricted role is blocked. | AI cannot be adopted until it can be controlled and audited. |
| **Cloud integration** | Containerized stack, private internal network for the ERP and database, SSO, secrets management, then an AWS deployment path. | One command brings the whole stack up on a clean machine. | It must run inside our network, securely. |
| **Managed AI operations** | Ops dashboard for cost per workflow and department, latency, failures, and human-override rate with alerts. | Overrides above the threshold trigger an alert. | Who watches this after launch? |

# 7. Reusable workflow design

The engine is one graph: intake, policy check, legacy lookup, risk score, human approval, execute. A config file decides what each step uses. Adding a new business process should mean writing a config and adding policy documents, not new graph code.

| **Config field** | **Workflow A: Procurement** | **Workflow B: IT Change** |
| --- | --- | --- |
| **Policy documents** | Procurement policy, vendor contracts | Security and compliance standards |
| **MCP tools** | lookup_vendor, check_budget, create_draft_order | System dependency lookup, change history |
| **Risk rules** | Price anomaly against vendor history | Blast radius from dependencies |
| **Approval rule** | Quote above proposed threshold of Rs 1,00,000 | High-risk changes escalate; low-risk auto-approve |
| **Approver role** | Finance manager | IT lead |

*Thresholds shown are proposed defaults and need business confirmation.*

# 8. Technology stack: current, planned, decision pending

**Decision status:** open. The right-hand column is the planned direction under discussion, not an approved choice.

| **Layer** | **Current** | **Planned direction** | **Notes** |
| --- | --- | --- | --- |
| **Backend API** | Scripts and Streamlit, no service | FastAPI (Python) | LangGraph, LiteLLM, Presidio and MCP are Python-first. |
| **User interface** | Streamlit | React with Vite | Needed for the approval screen and ops dashboard. |
| **Database** | Chroma (vectors only) | PostgreSQL with pgvector | Would also hold the checkpointer, audit log and role metadata. Legacy ERP stays a separate database. |
| **LLM gateway** | LiteLLM in process | LiteLLM as a proxy service | Routing, fallback and budgets. |
| **Observability** | LangSmith (optional) | Langfuse or OpenTelemetry | To be chosen. |
| **Governance** | None | Presidio or regex masking, JWT role claims, Keycloak SSO | Applied in gateway, retrieval and tools. |
| **Packaging and cloud** | Local virtual environment | Docker Compose, then AWS (ECS Fargate, RDS, Secrets Manager) | AWS matches the team's preference. |
| **Model provider** | NVIDIA NIM | Open | Depends on what clients allow. |

Considerations for the decision:

- **Durable approvals.** A human-approval pause only survives a restart if LangGraph has a persistent checkpointer, which points to Postgres early rather than later.
- **Retrieval rework.** Role filters and hybrid search sit on the retrieval layer. Staying on Chroma first means rewriting that layer after governance is added.
- **Pitch value.** A clickable approve and reject screen and an ops dashboard are more convincing in a demo than a Streamlit page.
- **Prior stack rules.** The AGENTS.md file in the prototype comes from another project (React, FastAPI, PostgreSQL) and is not binding here. Its stack can be adopted without adopting its multi-agent process rules.
- **Naming.** Avoid a package named platform; it clashes with Python's built-in module. Use core/ or nexus_core/.

# 9. Build plan

Phases are ordered by dependency. Effort estimates will be added once the stack decision is made.

| **Phase** | **Focus** | **Verification** |
| --- | --- | --- |
| **0** | Decisions and repository split into core/ and services/ | Tests pass with services importing core as a library, with no circular imports. |
| **1** | Platform core: role-tagged hybrid RAG, gateway, tracing, evaluation suite and CI | Restricted-role retrieval test passes; trace shows model, retrieval and tool spans; broken prompt fails CI. |
| **2** | Mock legacy ERP and MCP adapter | Agent discovers tools and completes a read and a write cycle against the legacy database. |
| **3** | Workflow engine, two workflows, approval pause | Both workflows run from config; paused run resumes after restart. |
| **4** | Governance hardening: PII masking, JWT roles, audit log | Audit view shows masked values; unauthorized tool and document access are blocked. |
| **5** | Approval dashboard and ops dashboard | Approve or reject resumes a run; override-rate alert fires in the demo. |
| **6** | Cloud packaging: containers, SSO, private network, AWS path | A single command brings the full stack up on a clean environment, with no dependence on local paths. |

# 10. Demo script and acceptance checks

1. **Reuse.** Run Workflow A, then Workflow B, changing only the config.
1. **Modernization.** Show a draft order written into the legacy database without any change to its code.
1. **Governance.** Send a prompt containing a bank account number and show it masked and logged; show a restricted role blocked.
1. **Approval.** Trigger a high-value quote, approve it in the dashboard, and watch the run finish.
1. **Operations.** Show cost per department and trigger the override-rate alert.
1. **Cloud.** Bring the stack up from scratch with one command.

# 11. Open decisions and risks

| **Decision** | **Options** | **Needed before** |
| --- | --- | --- |
| **Final technology stack** | See Section 8 | Phase 0 |
| **Model providers allowed** | NVIDIA NIM today; others depend on clients | Phase 1 |
| **Legacy ERP implementation** | Postgres with Python service, or a Java service with SOAP | Phase 2 |
| **Observability tool** | Langfuse or OpenTelemetry | Phase 1 |
| **Cloud scope for the PoC** | Docker Compose only, or a live AWS deployment | Phase 6 |

- **Flaky tests.** Current tests call a live model and can fail for non-code reasons. The golden dataset should use scoring thresholds instead of exact text.
- **Scope creep.** Five pillars plus a platform is large. Each phase has its own verification so it can be demonstrated even if later phases slip.
- **Secrets.** The prototype zip contains a .env file. Treat any key in it as exposed if the zip was shared, and rotate it.
