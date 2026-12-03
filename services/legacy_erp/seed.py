"""Idempotent seed data for the mock legacy ERP."""

from __future__ import annotations

from sqlalchemy.orm import Session

from services.legacy_erp.models import DeptBudget, POLedger, VendorMaster

_SEED_VENDORS = [
    {
        "VND_ID": "VND-1001",
        "VND_NM": "Acme Industrial",
        "STS_CD": "ACT",
        "HIST_AVG_AMT": 45000.0,
        "LAST_ORD_DT": "20261015",
        "RISK_TIER": "L",
        "ACCT_NO": "ACCT-9012-3401",
    },
    {
        "VND_ID": "VND-1002",
        "VND_NM": "Nimbus Cloud Supplies",
        "STS_CD": "ACT",
        "HIST_AVG_AMT": 82000.0,
        "LAST_ORD_DT": "20261102",
        "RISK_TIER": "M",
        "ACCT_NO": "ACCT-9012-7788",
    },
    {
        "VND_ID": "VND-1003",
        "VND_NM": "Zenith Hardware",
        "STS_CD": "HOLD",
        "HIST_AVG_AMT": 120000.0,
        "LAST_ORD_DT": "20260819",
        "RISK_TIER": "H",
        "ACCT_NO": "ACCT-9012-9911",
    },
]

_SEED_BUDGETS = [
    {
        "DEPT_CD": "FIN",
        "FY_YR": "2026",
        "ALLOC_AMT": 500000.0,
        "USED_AMT": 125000.0,
        "STS_CD": "OPEN",
    },
    {
        "DEPT_CD": "IT",
        "FY_YR": "2026",
        "ALLOC_AMT": 750000.0,
        "USED_AMT": 310000.0,
        "STS_CD": "OPEN",
    },
    {
        "DEPT_CD": "OPS",
        "FY_YR": "2026",
        "ALLOC_AMT": 400000.0,
        "USED_AMT": 390000.0,
        "STS_CD": "OPEN",
    },
]

_SEED_POS = [
    {
        "PO_NUM": "PO-2026-0001",
        "VND_ID": "VND-1001",
        "DEPT_CD": "OPS",
        "ORD_AMT": 42000.0,
        "STS_CD": "APPR",
        "CRT_DT": "20261015",
        "ITM_DESC": "Industrial safety sensors",
    },
    {
        "PO_NUM": "PO-2026-0002",
        "VND_ID": "VND-1002",
        "DEPT_CD": "IT",
        "ORD_AMT": 85000.0,
        "STS_CD": "APPR",
        "CRT_DT": "20261102",
        "ITM_DESC": "Cloud compute rack expansion",
    },
    {
        "PO_NUM": "PO-2026-0003",
        "VND_ID": "VND-1003",
        "DEPT_CD": "FIN",
        "ORD_AMT": 118000.0,
        "STS_CD": "APPR",
        "CRT_DT": "20260819",
        "ITM_DESC": "Legacy server hardware refresh",
    },
]


def seed_legacy_erp(session: Session) -> None:
    """Insert baseline legacy ERP records idempotently."""
    for vendor in _SEED_VENDORS:
        if session.get(VendorMaster, vendor["VND_ID"]) is None:
            session.add(VendorMaster(**vendor))

    for budget in _SEED_BUDGETS:
        if session.get(DeptBudget, budget["DEPT_CD"]) is None:
            session.add(DeptBudget(**budget))

    for po in _SEED_POS:
        if session.get(POLedger, po["PO_NUM"]) is None:
            session.add(POLedger(**po))

    session.commit()
