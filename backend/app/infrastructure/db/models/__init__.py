"""Registro central de modelos ORM para autodescubrimiento de Alembic."""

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
from app.infrastructure.db.models.purchase_models import (
    PurchaseOrderLineModel,
    PurchaseOrderModel,
    SupplierModel,
)
from app.infrastructure.db.models.user_model import UserModel

__all__ = [
    "CashAccountModel",
    "CashMovementModel",
    "CategoryModel",
    "ExpenseCategoryModel",
    "ProductModel",
    "PurchaseOrderLineModel",
    "PurchaseOrderModel",
    "StockMovementModel",
    "SupplierModel",
    "UserModel",
]
