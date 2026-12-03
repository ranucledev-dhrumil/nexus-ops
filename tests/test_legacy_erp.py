"""Unit tests for the mock legacy ERP models, seed, and service."""

from __future__ import annotations

from sqlalchemy import create_engine, func, select

from services.legacy_erp import LegacyERPService, seed_legacy_erp
from services.legacy_erp.db import get_erp_session_factory
from services.legacy_erp.models import DeptBudget, ERPBase, POLedger, VendorMaster


def _setup_sqlite_service() -> tuple[LegacyERPService, object]:
    engine = create_engine("sqlite:///:memory:")
    ERPBase.metadata.create_all(engine)
    session_factory = get_erp_session_factory(engine)
    with session_factory() as session:
        seed_legacy_erp(session)
    return LegacyERPService(session_factory), session_factory


def test_legacy_tables_have_zero_foreign_keys() -> None:
    """VENDOR_MASTER, DEPT_BUDGET, and PO_LEDGER must have zero foreign keys."""
    for table_name in ("VENDOR_MASTER", "DEPT_BUDGET", "PO_LEDGER"):
        table = ERPBase.metadata.tables[table_name]
        assert len(table.foreign_keys) == 0


def test_seed_legacy_erp_is_idempotent() -> None:
    """Calling seed_legacy_erp twice produces identical row counts."""
    _, session_factory = _setup_sqlite_service()
    with session_factory() as session:
        seed_legacy_erp(session)
        vendor_count = session.scalar(select(func.count()).select_from(VendorMaster))
        budget_count = session.scalar(select(func.count()).select_from(DeptBudget))
        po_count = session.scalar(select(func.count()).select_from(POLedger))

    assert vendor_count == 3
    assert budget_count == 3
    assert po_count == 3


def test_legacy_erp_read_operations() -> None:
    """Verify vendor, budget, and PO read operations return expected raw legacy dicts."""
    service, _ = _setup_sqlite_service()

    vendor = service.get_vendor_record("VND-1001")
    assert vendor is not None
    assert vendor["VND_NM"] == "Acme Industrial"
    assert vendor["STS_CD"] == "ACT"

    matches = service.find_vendor_by_name("nimbus")
    assert len(matches) == 1
    assert matches[0]["VND_ID"] == "VND-1002"

    budget = service.get_dept_budget("FIN")
    assert budget is not None
    assert budget["AVAIL_AMT"] == 375000.0

    pos = service.list_vendor_pos("VND-1001")
    assert len(pos) == 1
    assert pos[0]["STS_CD"] == "APPR"


def test_create_draft_po_persists_drft_row() -> None:
    """create_draft_po inserts a DRFT row with an 8-digit YYYYMMDD CRT_DT."""
    service, _ = _setup_sqlite_service()

    draft = service.create_draft_po(
        vnd_id="VND-1002",
        dept_cd="IT",
        ord_amt=65000.0,
        itm_desc="GPU node cables",
    )

    assert draft["STS_CD"] == "DRFT"
    assert len(draft["CRT_DT"]) == 8 and draft["CRT_DT"].isdigit()

    pos = service.list_vendor_pos("VND-1002")
    assert any(po["PO_NUM"] == draft["PO_NUM"] and po["STS_CD"] == "DRFT" for po in pos)
