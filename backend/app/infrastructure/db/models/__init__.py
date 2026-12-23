"""Registro central de modelos ORM para autodescubrimiento de Alembic."""

from app.infrastructure.db.models.catalog_models import (
    CategoryModel,
    ProductModel,
    StockMovementModel,
)
from app.infrastructure.db.models.user_model import UserModel

__all__ = ["CategoryModel", "ProductModel", "StockMovementModel", "UserModel"]
