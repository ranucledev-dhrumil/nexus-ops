"""Python service wrapping the mock legacy ERP tables."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from services.legacy_erp.models import DeptBudget, POLedger, VendorMaster


def _vendor_to_dict(row: VendorMaster) -> dict:
    return {
        "VND_ID": row.VND_ID,
        "VND_NM": row.VND_NM,
        "STS_CD": row.STS_CD,
        "HIST_AVG_AMT": row.HIST_AVG_AMT,
        "LAST_ORD_DT": row.LAST_ORD_DT,
        "RISK_TIER": row.RISK_TIER,
        "ACCT_NO": row.ACCT_NO,
    }


def _budget_to_dict(row: DeptBudget) -> dict:
    return {
        "DEPT_CD": row.DEPT_CD,
        "FY_YR": row.FY_YR,
        "ALLOC_AMT": row.ALLOC_AMT,
        "USED_AMT": row.USED_AMT,
        "AVAIL_AMT": row.ALLOC_AMT - row.USED_AMT,
        "STS_CD": row.STS_CD,
    }


def _po_to_dict(row: POLedger) -> dict:
    return {
        "PO_NUM": row.PO_NUM,
        "VND_ID": row.VND_ID,
        "DEPT_CD": row.DEPT_CD,
        "ORD_AMT": row.ORD_AMT,
        "STS_CD": row.STS_CD,
        "CRT_DT": row.CRT_DT,
        "ITM_DESC": row.ITM_DESC,
    }


class LegacyERPService:
    """Read/write operations against the legacy ERP database using raw legacy fields."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def get_vendor_record(self, vnd_id: str) -> dict | None:
        """Fetch a single VENDOR_MASTER record by VND_ID."""
        with self._session_factory() as session:
            row = session.get(VendorMaster, vnd_id)
            return _vendor_to_dict(row) if row is not None else None

    def find_vendor_by_name(self, name_query: str) -> list[dict]:
        """Search VENDOR_MASTER by partial case-insensitive VND_NM match."""
        with self._session_factory() as session:
            stmt = select(VendorMaster).where(VendorMaster.VND_NM.ilike(f"%{name_query}%"))
            return [_vendor_to_dict(row) for row in session.scalars(stmt).all()]

    def get_dept_budget(self, dept_cd: str) -> dict | None:
        """Fetch a DEPT_BUDGET record by DEPT_CD including computed AVAIL_AMT."""
        with self._session_factory() as session:
            row = session.get(DeptBudget, dept_cd)
            return _budget_to_dict(row) if row is not None else None

    def list_vendor_pos(self, vnd_id: str) -> list[dict]:
        """List PO_LEDGER entries for a given VND_ID."""
        with self._session_factory() as session:
            stmt = select(POLedger).where(POLedger.VND_ID == vnd_id).order_by(POLedger.CRT_DT)
            return [_po_to_dict(row) for row in session.scalars(stmt).all()]

    def create_draft_po(
        self,
        vnd_id: str,
        dept_cd: str,
        ord_amt: float,
        itm_desc: str,
    ) -> dict:
        """Insert a draft purchase order into PO_LEDGER with STS_CD='DRFT'."""
        now_dt = datetime.now(UTC).strftime("%Y%m%d")
        po_num = f"PO-{now_dt[:4]}-{uuid4().hex[:6].upper()}"
        row = POLedger(
            PO_NUM=po_num,
            VND_ID=vnd_id,
            DEPT_CD=dept_cd,
            ORD_AMT=ord_amt,
            STS_CD="DRFT",
            CRT_DT=now_dt,
            ITM_DESC=itm_desc,
        )
        with self._session_factory() as session:
            session.add(row)
            session.commit()
            return _po_to_dict(row)
