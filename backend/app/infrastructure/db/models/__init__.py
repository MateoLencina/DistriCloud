"""Registro central de modelos ORM para autodescubrimiento de Alembic."""

from app.infrastructure.db.models.account_models import (
    CreditNoteLineModel,
    CreditNoteModel,
)
from app.infrastructure.db.models.cash_models import (
    CashAccountModel,
    CashMovementModel,
    ExpenseCategoryModel,
)
from app.infrastructure.db.models.catalog_models import (
    CategoryModel,
    ProductModel,
    StockMovementModel,
)
from app.infrastructure.db.models.commercial_models import (
    AgendaItemModel,
    PriceListModel,
)
from app.infrastructure.db.models.fiscal_models import FiscalProfileModel
from app.infrastructure.db.models.promotion_models import PromotionModel
from app.infrastructure.db.models.purchase_models import (
    PurchaseOrderLineModel,
    PurchaseOrderModel,
    SupplierModel,
)
from app.infrastructure.db.models.sales_models import (
    CustomerModel,
    SaleOrderLineModel,
    SaleOrderModel,
)
from app.infrastructure.db.models.settings_models import SystemSettingsModel
from app.infrastructure.db.models.user_model import UserModel

__all__ = [
    "AgendaItemModel",
    "CashAccountModel",
    "CashMovementModel",
    "CategoryModel",
    "CreditNoteLineModel",
    "CreditNoteModel",
    "CustomerModel",
    "ExpenseCategoryModel",
    "FiscalProfileModel",
    "PriceListModel",
    "ProductModel",
    "PromotionModel",
    "PurchaseOrderLineModel",
    "PurchaseOrderModel",
    "SaleOrderLineModel",
    "SaleOrderModel",
    "StockMovementModel",
    "SupplierModel",
    "SystemSettingsModel",
    "UserModel",
]
