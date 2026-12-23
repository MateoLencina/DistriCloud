"""Implementación SQLAlchemy 2.0 de repositorios de Categorías, Productos y Kardex."""

from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.domain.entities.catalog import Category, Product, StockMovement
from app.infrastructure.db.models.catalog_models import (
    CategoryModel,
    ProductModel,
    StockMovementModel,
)


class SqlAlchemyCategoryRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, category_id: UUID) -> Category | None:
        model = self._session.get(CategoryModel, category_id)
        return model.to_entity() if model is not None else None

    def get_by_name(self, name: str) -> Category | None:
        stmt = select(CategoryModel).where(
            func.lower(CategoryModel.name) == name.strip().lower()
        )
        model = self._session.scalar(stmt)
        return model.to_entity() if model is not None else None

    def list_all(self) -> list[Category]:
        stmt = select(CategoryModel).order_by(CategoryModel.name.asc())
        return [m.to_entity() for m in self._session.scalars(stmt).all()]

    def save(self, category: Category) -> Category:
        model = CategoryModel.from_entity(category)
        self._session.add(model)
        self._session.commit()
        self._session.refresh(model)
        return model.to_entity()


class SqlAlchemyProductRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, product_id: UUID) -> Product | None:
        model = self._session.get(ProductModel, product_id)
        return model.to_entity() if model is not None else None

    def get_by_code(self, code: str) -> Product | None:
        stmt = select(ProductModel).where(ProductModel.code == code.strip().upper())
        model = self._session.scalar(stmt)
        return model.to_entity() if model is not None else None

    def next_sequential_code(self) -> str:
        """Calcula el siguiente código numérico correlativo (1, 2, 3...) sin colisiones."""
        existing_codes = set(self._session.scalars(select(ProductModel.code)).all())
        numeric_codes = [int(c) for c in existing_codes if c.isdigit()]
        candidate = (max(numeric_codes) + 1) if numeric_codes else 1
        while str(candidate) in existing_codes:
            candidate += 1
        return str(candidate)

    def list_all(
        self,
        category_id: UUID | None = None,
        search: str | None = None,
    ) -> list[Product]:
        stmt = select(ProductModel)
        if category_id is not None:
            stmt = stmt.where(ProductModel.category_id == category_id)
        if search and search.strip():
            term = f"%{search.strip().lower()}%"
            stmt = stmt.where(
                or_(
                    func.lower(ProductModel.name).like(term),
                    func.lower(ProductModel.code).like(term),
                )
            )
        stmt = stmt.order_by(ProductModel.created_at.desc())
        return [m.to_entity() for m in self._session.scalars(stmt).all()]

    def save(self, product: Product, commit: bool = True) -> Product:
        assert product.sale_price is not None
        existing = self._session.get(ProductModel, product.id)
        if existing is None:
            model = ProductModel.from_entity(product)
            self._session.add(model)
        else:
            existing.code = product.code
            existing.name = product.name
            existing.category_id = product.category_id
            existing.current_stock = product.current_stock
            existing.cost_price_1 = product.cost_price_1
            existing.cost_price_2 = product.cost_price_2
            existing.margin_percent = product.margin_percent
            existing.sale_price = product.sale_price
            existing.is_active = product.is_active
            model = existing

        if commit:
            self._session.commit()
            self._session.refresh(model)
        else:
            self._session.flush()
        return model.to_entity()


class SqlAlchemyStockMovementRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_by_product(self, product_id: UUID) -> list[StockMovement]:
        stmt = (
            select(StockMovementModel)
            .where(StockMovementModel.product_id == product_id)
            .order_by(StockMovementModel.occurred_at.desc())
        )
        return [m.to_entity() for m in self._session.scalars(stmt).all()]

    def save(self, movement: StockMovement, commit: bool = True) -> StockMovement:
        model = StockMovementModel.from_entity(movement)
        self._session.add(model)
        if commit:
            self._session.commit()
            self._session.refresh(model)
        else:
            self._session.flush()
        return model.to_entity()
