"""FastMCP adapter wrapping the mock LegacyERPService."""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from services.legacy_erp.service import LegacyERPService


def create_erp_mcp(erp_service: LegacyERPService) -> FastMCP:
    """Create a FastMCP server exposing typed ERP read/write tools."""
    mcp = FastMCP("nexusops-erp")

    @mcp.tool()
    def lookup_vendor(vendor_id_or_name: str) -> dict[str, Any]:
        """Look up a vendor by ID or partial name without exposing bank account numbers."""
        record = erp_service.get_vendor_record(vendor_id_or_name)
        if record is None:
            matches = erp_service.find_vendor_by_name(vendor_id_or_name)
            if not matches:
                return {"found": False, "query": vendor_id_or_name}
            record = matches[0]

        pos = erp_service.list_vendor_pos(record["VND_ID"])
        return {
            "found": True,
            "vendor_id": record["VND_ID"],
            "name": record["VND_NM"],
            "status": record["STS_CD"],
            "historical_avg_amount": record["HIST_AVG_AMT"],
            "last_order_date": record["LAST_ORD_DT"],
            "risk_tier": record["RISK_TIER"],
            "recent_po_count": len(pos),
        }

    @mcp.tool()
    def check_budget(department: str, amount: float) -> dict[str, Any]:
        """Check whether a department has sufficient available budget for an amount."""
        budget = erp_service.get_dept_budget(department)
        if budget is None:
            return {
                "found": False,
                "department": department,
                "sufficient": False,
            }

        available = float(budget["AVAIL_AMT"])
        return {
            "found": True,
            "department": budget["DEPT_CD"],
            "allocated": float(budget["ALLOC_AMT"]),
            "used": float(budget["USED_AMT"]),
            "available": available,
            "status": budget["STS_CD"],
            "sufficient": budget["STS_CD"] == "OPEN" and available >= amount,
        }

    @mcp.tool()
    def create_draft_order(
        vendor_id: str,
        department: str,
        amount: float,
        description: str,
    ) -> dict[str, Any]:
        """Create a draft purchase order (STS_CD='DRFT') in the legacy ERP ledger."""
        po = erp_service.create_draft_po(
            vnd_id=vendor_id,
            dept_cd=department,
            ord_amt=amount,
            itm_desc=description,
        )
        return {
            "po_number": po["PO_NUM"],
            "vendor_id": po["VND_ID"],
            "department": po["DEPT_CD"],
            "amount": float(po["ORD_AMT"]),
            "status": po["STS_CD"],
            "created_date": po["CRT_DT"],
            "description": po["ITM_DESC"],
        }

    return mcp
