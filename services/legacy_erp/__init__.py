"""Mock legacy ERP package."""

from services.legacy_erp.seed import seed_legacy_erp
from services.legacy_erp.service import LegacyERPService

__all__ = ["LegacyERPService", "seed_legacy_erp"]
