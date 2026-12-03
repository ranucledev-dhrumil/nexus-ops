"""Legacy ERP SQLAlchemy models with cryptic columns and zero foreign keys."""

from __future__ import annotations

from sqlalchemy import Float, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class ERPBase(DeclarativeBase):
    """Separate declarative base for the legacy ERP database."""


class VendorMaster(ERPBase):
    """Legacy VENDOR_MASTER table."""

    __tablename__ = "VENDOR_MASTER"

    VND_ID: Mapped[str] = mapped_column(String(32), primary_key=True)
    VND_NM: Mapped[str] = mapped_column(String(256), nullable=False)
    STS_CD: Mapped[str] = mapped_column(String(8), nullable=False)
    HIST_AVG_AMT: Mapped[float] = mapped_column(Float, nullable=False)
    LAST_ORD_DT: Mapped[str] = mapped_column(String(8), nullable=False)
    RISK_TIER: Mapped[str] = mapped_column(String(1), nullable=False)
    ACCT_NO: Mapped[str] = mapped_column(String(64), nullable=False)


class DeptBudget(ERPBase):
    """Legacy DEPT_BUDGET table."""

    __tablename__ = "DEPT_BUDGET"

    DEPT_CD: Mapped[str] = mapped_column(String(16), primary_key=True)
    FY_YR: Mapped[str] = mapped_column(String(4), nullable=False)
    ALLOC_AMT: Mapped[float] = mapped_column(Float, nullable=False)
    USED_AMT: Mapped[float] = mapped_column(Float, nullable=False)
    STS_CD: Mapped[str] = mapped_column(String(8), nullable=False)


class POLedger(ERPBase):
    """Legacy PO_LEDGER table (no foreign keys)."""

    __tablename__ = "PO_LEDGER"

    PO_NUM: Mapped[str] = mapped_column(String(32), primary_key=True)
    VND_ID: Mapped[str] = mapped_column(String(32), nullable=False)
    DEPT_CD: Mapped[str] = mapped_column(String(16), nullable=False)
    ORD_AMT: Mapped[float] = mapped_column(Float, nullable=False)
    STS_CD: Mapped[str] = mapped_column(String(8), nullable=False)
    CRT_DT: Mapped[str] = mapped_column(String(8), nullable=False)
    ITM_DESC: Mapped[str] = mapped_column(String(512), nullable=False)
