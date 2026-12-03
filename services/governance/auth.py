"""JWT role verification (HS256 dev tokens + RS256 OIDC/JWKS) and tool RBAC enforcement."""

from __future__ import annotations

from typing import Any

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

_KNOWN_ROLES = ("ADMIN", "FINANCE_MANAGER", "IT_LEAD", "FINANCE", "DEVELOPER", "GUEST")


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
    """Issue a signed HS256 JWT containing sub, role, and department claims."""
    cfg = settings or get_settings()
    payload = {"sub": sub, "role": role, "department": department}
    return jwt.encode(payload, cfg.jwt_secret, algorithm=cfg.jwt_algorithm)


def _extract_role(decoded: dict[str, Any]) -> str:
    direct_role = decoded.get("role")
    if isinstance(direct_role, str) and direct_role:
        return direct_role

    realm_roles = decoded.get("realm_access", {}).get("roles", [])
    if isinstance(realm_roles, list):
        for candidate in _KNOWN_ROLES:
            if candidate in realm_roles:
                return candidate
    return "GUEST"


def verify_token(
    token: str,
    settings: Settings | None = None,
    *,
    jwk_client: Any | None = None,
) -> TokenClaims:
    """Verify an HS256 dev JWT or an RS256 OIDC/JWKS JWT and return TokenClaims."""
    cfg = settings or get_settings()
    if cfg.oidc_jwks_url:
        client = jwk_client or jwt.PyJWKClient(cfg.oidc_jwks_url)
        signing_key = client.get_signing_key_from_jwt(token)
        decode_kwargs: dict[str, Any] = {"algorithms": ["RS256"]}
        if cfg.oidc_issuer:
            decode_kwargs["issuer"] = cfg.oidc_issuer
        if cfg.oidc_audience:
            decode_kwargs["audience"] = cfg.oidc_audience
        else:
            decode_kwargs["options"] = {"verify_aud": False}
        decoded = jwt.decode(token, signing_key.key, **decode_kwargs)
        return TokenClaims(
            sub=str(decoded.get("sub", "unknown")),
            role=_extract_role(decoded),
            department=str(decoded.get("department", "general")),
        )

    decoded = jwt.decode(token, cfg.jwt_secret, algorithms=[cfg.jwt_algorithm])
    return TokenClaims.model_validate(decoded)


def authorize_tool(role: str, tool_name: str) -> None:
    """Enforce role-based access control on MCP tools; raise PermissionError if denied."""
    allowed = _ROLE_TOOL_PERMISSIONS.get(role, set())
    if "*" in allowed or tool_name in allowed:
        return
    raise PermissionError(f"Role '{role}' is not permitted to invoke tool '{tool_name}'.")
