"""JWT role verification and tool RBAC enforcement."""

from __future__ import annotations

import jwt
from pydantic import BaseModel

from core.config import Settings, get_settings

_ROLE_TOOL_PERMISSIONS: dict[str, set[str]] = {
    "GUEST": set(),
    "FINANCE": {"lookup_vendor", "check_budget", "create_draft_order"},
    "FINANCE_MANAGER": {"lookup_vendor", "check_budget", "create_draft_order"},
    "DEVELOPER": {"lookup_system_dependencies", "get_change_history"},
    "IT_LEAD": {"lookup_system_dependencies", "get_change_history"},
    "ADMIN": {"*"},
}


class TokenClaims(BaseModel):
    """Verified JWT claims for a NexusOps caller."""

    sub: str
    role: str
    department: str


def issue_token(
    sub: str,
    role: str,
    department: str,
    settings: Settings | None = None,
) -> str:
    """Issue a signed JWT containing sub, role, and department claims."""
    cfg = settings or get_settings()
    payload = {"sub": sub, "role": role, "department": department}
    return jwt.encode(payload, cfg.jwt_secret, algorithm=cfg.jwt_algorithm)


def verify_token(token: str, settings: Settings | None = None) -> TokenClaims:
    """Verify a JWT and return parsed TokenClaims."""
    cfg = settings or get_settings()
    decoded = jwt.decode(token, cfg.jwt_secret, algorithms=[cfg.jwt_algorithm])
    return TokenClaims.model_validate(decoded)


def authorize_tool(role: str, tool_name: str) -> None:
    """Enforce role-based access control on MCP tools; raise PermissionError if denied."""
    allowed = _ROLE_TOOL_PERMISSIONS.get(role, set())
    if "*" in allowed or tool_name in allowed:
        return
    raise PermissionError(f"Role '{role}' is not permitted to invoke tool '{tool_name}'.")
