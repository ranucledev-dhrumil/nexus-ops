"""FastMCP server exposing IT change dependency and history tools."""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

_SERVICE_CATALOG: dict[str, dict[str, Any]] = {
    "payments-api": {
        "service": "payments-api",
        "tier": "critical",
        "upstream": ["auth-gateway", "postgres-primary"],
        "downstream": ["checkout-web", "billing-worker", "ledger-sync"],
    },
    "auth-gateway": {
        "service": "auth-gateway",
        "tier": "critical",
        "upstream": ["identity-db"],
        "downstream": ["payments-api", "admin-portal", "checkout-web"],
    },
    "reporting-worker": {
        "service": "reporting-worker",
        "tier": "low",
        "upstream": ["analytics-replica"],
        "downstream": [],
    },
}

_CHANGE_HISTORY: dict[str, list[dict[str, Any]]] = {
    "payments-api": [
        {
            "change_id": "CHG-401",
            "date": "2026-11-18",
            "risk": "high",
            "outcome": "succeeded",
            "summary": "Upgraded settlement retry queue",
        },
        {
            "change_id": "CHG-389",
            "date": "2026-10-29",
            "risk": "high",
            "outcome": "rolled_back",
            "summary": "TLS cipher rotation caused timeout spike",
        },
    ],
    "auth-gateway": [
        {
            "change_id": "CHG-395",
            "date": "2026-11-10",
            "risk": "medium",
            "outcome": "succeeded",
            "summary": "Rotated JWT signing key",
        }
    ],
    "reporting-worker": [
        {
            "change_id": "CHG-372",
            "date": "2026-10-05",
            "risk": "low",
            "outcome": "succeeded",
            "summary": "Updated CSV export batch size",
        }
    ],
}


def create_it_change_mcp() -> FastMCP:
    """Create a FastMCP server for IT change dependency and history lookups."""
    mcp = FastMCP("nexusops-it-change")

    @mcp.tool()
    def lookup_system_dependencies(service_name: str) -> dict[str, Any]:
        """Return upstream/downstream dependencies and blast radius for a service."""
        entry = _SERVICE_CATALOG.get(
            service_name,
            {
                "service": service_name,
                "tier": "standard",
                "upstream": [],
                "downstream": [],
            },
        )
        return {
            **entry,
            "blast_radius_count": len(entry["downstream"]),
        }

    @mcp.tool()
    def get_change_history(service_name: str) -> list[dict[str, Any]]:
        """Return recent deployment and incident history records for a service."""
        return list(_CHANGE_HISTORY.get(service_name, []))

    return mcp
