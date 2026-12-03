"""FastAPI governance API with JWT Bearer auth, RBAC, and PII-masked audit logging."""

from pathlib import Path
from typing import Annotated, Any

import jwt
from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from core.config import Settings, get_settings
from core.db import create_db_engine, get_session_factory
from core.gateway import LLMGateway
from core.mcp_client import MCPToolClient
from core.rag import HybridRetriever, PgVectorChunkStore
from core.tracing import Tracer
from core.workflow_engine import create_sqlite_checkpointer
from services.governance import AuditLogger, TokenClaims, authorize_tool, verify_token
from services.legacy_erp import LegacyERPService
from services.legacy_erp.db import create_erp_engine, get_erp_session_factory
from services.mcp_servers import create_erp_mcp, create_it_change_mcp
from services.workflows import WorkflowRunner

_bearer_scheme = HTTPBearer(auto_error=False)


class StartWorkflowBody(BaseModel):
    """Request body for starting a workflow run."""

    run_id: str
    request: dict[str, Any] = Field(default_factory=dict)


class ResumeWorkflowBody(BaseModel):
    """Request body for resuming a paused workflow run."""

    run_id: str
    approved: bool
    comment: str = ""


class RagQueryBody(BaseModel):
    """Request body for role-filtered RAG retrieval."""

    query: str
    department: str | None = None
    top_k: int = 5


def _build_default_dependencies(
    settings: Settings,
) -> tuple[WorkflowRunner, AuditLogger]:
    session_factory = get_session_factory(create_db_engine(settings.database_url))
    erp_session_factory = get_erp_session_factory(create_erp_engine())
    gateway = LLMGateway(settings=settings)
    retriever = HybridRetriever(gateway=gateway, store=PgVectorChunkStore(session_factory))
    erp_service = LegacyERPService(erp_session_factory)
    mcp_clients = {
        "erp": MCPToolClient(create_erp_mcp(erp_service)),
        "it_change": MCPToolClient(create_it_change_mcp()),
    }
    runner = WorkflowRunner(
        retriever=retriever,
        gateway=gateway,
        mcp_clients=mcp_clients,
        tracer=Tracer(settings),
        checkpointer=create_sqlite_checkpointer(Path(".nexusops_checkpoints.db")),
    )
    audit_logger = AuditLogger(session_factory)
    return runner, audit_logger


def create_app(
    *,
    settings: Settings | None = None,
    runner: WorkflowRunner | None = None,
    audit_logger: AuditLogger | None = None,
) -> FastAPI:
    """Create and configure the NexusOps FastAPI governance application."""
    cfg = settings or get_settings()
    if runner is None or audit_logger is None:
        default_runner, default_audit = _build_default_dependencies(cfg)
        active_runner = runner or default_runner
        active_audit = audit_logger or default_audit
    else:
        active_runner = runner
        active_audit = audit_logger

    app = FastAPI(title="NexusOps Governance API", version="0.1.0")

    def get_current_claims(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    ) -> TokenClaims:
        if credentials is None or not credentials.credentials:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing bearer token",
            )
        try:
            return verify_token(credentials.credentials, settings=cfg)
        except (jwt.PyJWTError, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired bearer token",
            ) from exc

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/workflows")
    def list_workflows(
        claims: Annotated[TokenClaims, Depends(get_current_claims)],
    ) -> dict[str, list[str]]:
        _ = claims
        return {"workflows": active_runner.list_workflows()}

    @app.post("/workflows/{workflow_id}/start")
    def start_workflow(
        workflow_id: str,
        body: StartWorkflowBody,
        claims: Annotated[TokenClaims, Depends(get_current_claims)],
    ) -> dict[str, Any]:
        try:
            wf_config = active_runner.get_config(workflow_id)
        except KeyError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown workflow: {workflow_id}",
            ) from exc

        try:
            if "*" not in wf_config.allowed_roles and claims.role not in wf_config.allowed_roles:
                raise PermissionError(
                    f"Role '{claims.role}' is not authorized for workflow '{workflow_id}'."
                )
            for step in wf_config.lookup_tools:
                authorize_tool(claims.role, step.tool_name)
            if wf_config.execute_tool is not None:
                authorize_tool(claims.role, wf_config.execute_tool.tool_name)
        except PermissionError as exc:
            active_audit.record_event(
                run_id=body.run_id,
                workflow_id=workflow_id,
                actor_sub=claims.sub,
                actor_role=claims.role,
                department=wf_config.department,
                action="workflow.start",
                status="BLOCKED",
                payload={"request": body.request, "reason": str(exc)},
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=str(exc),
            ) from exc

        result = active_runner.start(
            workflow_id,
            body.run_id,
            role=claims.role,
            request=body.request,
        )
        active_audit.record_event(
            run_id=body.run_id,
            workflow_id=workflow_id,
            actor_sub=claims.sub,
            actor_role=claims.role,
            department=wf_config.department,
            action="workflow.start",
            status=str(result.get("status", "UNKNOWN")),
            payload={
                "request": body.request,
                "risk_level": result.get("risk_level"),
                "risk_reasons": result.get("risk_reasons", []),
            },
        )
        return {
            "run_id": body.run_id,
            "workflow_id": workflow_id,
            "status": result.get("status"),
            "risk_level": result.get("risk_level"),
            "risk_reasons": result.get("risk_reasons", []),
            "execution_result": result.get("execution_result"),
        }

    @app.post("/workflows/{workflow_id}/resume")
    def resume_workflow(
        workflow_id: str,
        body: ResumeWorkflowBody,
        claims: Annotated[TokenClaims, Depends(get_current_claims)],
    ) -> dict[str, Any]:
        try:
            wf_config = active_runner.get_config(workflow_id)
        except KeyError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown workflow: {workflow_id}",
            ) from exc

        if claims.role not in {wf_config.approver_role, "ADMIN"}:
            reason = (
                f"Role '{claims.role}' cannot approve/resume '{workflow_id}'; "
                f"requires '{wf_config.approver_role}' or 'ADMIN'."
            )
            active_audit.record_event(
                run_id=body.run_id,
                workflow_id=workflow_id,
                actor_sub=claims.sub,
                actor_role=claims.role,
                department=wf_config.department,
                action="workflow.resume",
                status="BLOCKED",
                payload={"approved": body.approved, "comment": body.comment, "reason": reason},
            )
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=reason)

        result = active_runner.resume(
            workflow_id,
            body.run_id,
            approved=body.approved,
            reviewer=claims.sub,
            comment=body.comment,
        )
        active_audit.record_event(
            run_id=body.run_id,
            workflow_id=workflow_id,
            actor_sub=claims.sub,
            actor_role=claims.role,
            department=wf_config.department,
            action="workflow.resume",
            status=str(result.get("status", "UNKNOWN")),
            payload={
                "approved": body.approved,
                "comment": body.comment,
                "execution_result": result.get("execution_result"),
            },
        )
        return {
            "run_id": body.run_id,
            "workflow_id": workflow_id,
            "status": result.get("status"),
            "execution_result": result.get("execution_result"),
        }

    @app.post("/rag/query")
    def rag_query(
        body: RagQueryBody,
        claims: Annotated[TokenClaims, Depends(get_current_claims)],
    ) -> dict[str, Any]:
        hits = active_runner.retriever.retrieve(
            body.query,
            role=claims.role,
            department=body.department,
            top_k=body.top_k,
        )
        active_audit.record_event(
            run_id="rag-query",
            workflow_id="rag",
            actor_sub=claims.sub,
            actor_role=claims.role,
            department=body.department or claims.department,
            action="rag.query",
            status="ALLOWED",
            payload={"query": body.query, "returned_count": len(hits)},
        )
        return {
            "chunks": [
                {
                    "id": c.id,
                    "source": c.source,
                    "department": c.department,
                    "section": c.section,
                    "content": c.content,
                    "score": c.score,
                }
                for c in hits
            ],
            "count": len(hits),
        }

    @app.get("/audit")
    def get_audit_events(
        claims: Annotated[TokenClaims, Depends(get_current_claims)],
        limit: Annotated[int, Query(ge=1, le=500)] = 50,
    ) -> dict[str, list[dict[str, Any]]]:
        if claims.role == "GUEST":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="GUEST role cannot view audit logs.",
            )
        return {"events": active_audit.list_events(limit=limit)}

    return app
