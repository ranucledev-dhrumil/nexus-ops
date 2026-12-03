"""Tests for FastMCP servers, dynamic tool discovery, and ERP read/write cycle."""

from __future__ import annotations

import asyncio
from pathlib import Path

from sqlalchemy import create_engine

from core.config import Settings
from core.mcp_client import MCPToolClient
from core.tracing import Tracer
from services.legacy_erp import LegacyERPService, seed_legacy_erp
from services.legacy_erp.db import get_erp_session_factory
from services.legacy_erp.models import ERPBase
from services.mcp_servers import create_erp_mcp, create_it_change_mcp


def _build_erp_service(tmp_path: Path) -> LegacyERPService:
    db_file = tmp_path / "erp.db"
    engine = create_engine(f"sqlite:///{db_file}")
    ERPBase.metadata.create_all(engine)
    session_factory = get_erp_session_factory(engine)
    with session_factory() as session:
        seed_legacy_erp(session)
    return LegacyERPService(session_factory)


def test_dynamic_tool_discovery(tmp_path: Path) -> None:
    """MCPToolClient discovers all expected tools from both ERP and IT Change servers."""
    erp_mcp = create_erp_mcp(_build_erp_service(tmp_path))
    it_mcp = create_it_change_mcp()

    erp_tools = asyncio.run(MCPToolClient(erp_mcp).list_tools())
    it_tools = asyncio.run(MCPToolClient(it_mcp).list_tools())

    assert {t["name"] for t in erp_tools} == {
        "lookup_vendor",
        "check_budget",
        "create_draft_order",
    }
    assert {t["name"] for t in it_tools} == {
        "lookup_system_dependencies",
        "get_change_history",
    }


def test_erp_read_and_write_cycle(tmp_path: Path) -> None:
    """Agent reads vendor/budget via MCP, writes a draft PO, and verifies PO_LEDGER."""
    erp_service = _build_erp_service(tmp_path)
    client = MCPToolClient(create_erp_mcp(erp_service))

    async def _run():
        vendor = await client.call_tool("lookup_vendor", {"vendor_id_or_name": "VND-1001"})
        budget = await client.call_tool("check_budget", {"department": "FIN", "amount": 50000.0})
        draft = await client.call_tool(
            "create_draft_order",
            {
                "vendor_id": "VND-1001",
                "department": "FIN",
                "amount": 50000.0,
                "description": "Safety sensors batch",
            },
        )
        return vendor, budget, draft

    vendor, budget, draft = asyncio.run(_run())

    assert vendor["found"] is True
    assert vendor["name"] == "Acme Industrial"
    assert "ACCT_NO" not in vendor
    assert budget["sufficient"] is True
    assert draft["status"] == "DRFT"

    pos = erp_service.list_vendor_pos("VND-1001")
    assert any(po["PO_NUM"] == draft["po_number"] and po["STS_CD"] == "DRFT" for po in pos)


def test_it_change_tools_and_tool_span_tracing() -> None:
    """IT Change tools return structured dependency/history data and record 'tool' spans."""
    tracer = Tracer(Settings(_env_file=None))
    client = MCPToolClient(create_it_change_mcp())

    async def _run():
        with tracer.start_trace("it-change-mcp", workflow="it_change", department="it") as trace:
            deps = await client.call_tool(
                "lookup_system_dependencies",
                {"service_name": "payments-api"},
                trace=trace,
            )
            history = await client.call_tool(
                "get_change_history",
                {"service_name": "payments-api"},
                trace=trace,
            )
            return deps, history, trace

    deps, history, trace = asyncio.run(_run())

    assert deps["tier"] == "critical"
    assert deps["blast_radius_count"] == 3
    assert len(history) == 2
    assert [s.kind for s in trace.spans] == ["tool", "tool"]
    assert trace.spans[0].name == "mcp.lookup_system_dependencies"
