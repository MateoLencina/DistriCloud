"""Implementación SQLAlchemy 2.0 de repositorios de Categorías, Productos y Kardex."""

from collections.abc import Iterator
from uuid import UUID

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.domain.entities.catalog import Category, Product, StockMovement
from app.domain.enums import OrderDeliveryStatus
from app.infrastructure.db.models.account_models import CreditNoteLineModel
from app.infrastructure.db.models.catalog_models import (
    CategoryModel,
    ProductModel,
    StockMovementModel,
)
from app.infrastructure.db.models.purchase_models import (
    PurchaseOrderLineModel,
    PurchaseOrderModel,
)
from app.infrastructure.db.models.sales_models import (
    SaleOrderLineModel,
    SaleOrderModel,
)

_BULK_CHUNK_SIZE = 500


def _chunks(ids: list[UUID]) -> Iterator[list[UUID]]:
    """Divide listas grandes de IDs para no superar el límite de parámetros SQL."""
    for start in range(0, len(ids), _BULK_CHUNK_SIZE):
        yield ids[start : start + _BULK_CHUNK_SIZE]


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
        existing = self._session.get(CategoryModel, category.id)
        if existing is None:
            model = CategoryModel.from_entity(category)
            self._session.add(model)
        else:
            existing.name = category.name
            existing.parent_id = category.parent_id
            model = existing
        self._session.commit()
        self._session.refresh(model)
        return model.to_entity()

    def delete(self, category_id: UUID) -> None:
        self._session.execute(
            update(CategoryModel)
            .where(CategoryModel.parent_id == category_id)
            .values(parent_id=None)
        )
        self._session.execute(
            update(ProductModel)
            .where(ProductModel.category_id == category_id)
            .values(category_id=None)
        )
        self._session.execute(delete(CategoryModel).where(CategoryModel.id == category_id))
        self._session.commit()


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
        category_ids: list[UUID] | None = None,
    ) -> list[Product]:
        stmt = select(ProductModel)
        if category_ids is not None:
            stmt = stmt.where(ProductModel.category_id.in_(category_ids))
        elif category_id is not None:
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
            existing.vat_rate = product.vat_rate
            existing.is_active = product.is_active
            model = existing

        if commit:
            self._session.commit()
            self._session.refresh(model)
        else:
            self._session.flush()
        return model.to_entity()

    def has_active_order_references(self, product_id: UUID) -> bool:
        """Verifica si el producto figura en compras o ventas NO canceladas."""
        cancelled = OrderDeliveryStatus.CANCELLED.value
        p_stmt = (
            select(func.count())
            .select_from(PurchaseOrderLineModel)
            .join(
                PurchaseOrderModel,
                PurchaseOrderLineModel.purchase_order_id == PurchaseOrderModel.id,
            )
            .where(
                PurchaseOrderLineModel.product_id == product_id,
                PurchaseOrderModel.delivery_status != cancelled,
            )
        )
        if (self._session.scalar(p_stmt) or 0) > 0:
            return True

        s_stmt = (
            select(func.count())
            .select_from(SaleOrderLineModel)
            .join(
                SaleOrderModel,
                SaleOrderLineModel.sale_order_id == SaleOrderModel.id,
            )
            .where(
                SaleOrderLineModel.product_id == product_id,
                SaleOrderModel.delivery_status != cancelled,
            )
        )
        if (self._session.scalar(s_stmt) or 0) > 0:
            return True

        cn_stmt = (
            select(func.count())
            .select_from(CreditNoteLineModel)
            .where(CreditNoteLineModel.product_id == product_id)
        )
        return (self._session.scalar(cn_stmt) or 0) > 0

    def get_many_by_ids(self, product_ids: list[UUID]) -> list[Product]:
        found: list[Product] = []
        for chunk in _chunks(product_ids):
            stmt = select(ProductModel).where(ProductModel.id.in_(chunk))
            found.extend(m.to_entity() for m in self._session.scalars(stmt).all())
        return found

    def find_ids_with_active_order_references(self, product_ids: list[UUID]) -> set[UUID]:
        """Devuelve en 2 consultas por bloque los productos usados en pedidos NO cancelados."""
        cancelled = OrderDeliveryStatus.CANCELLED.value
        referenced: set[UUID] = set()
        for chunk in _chunks(product_ids):
            p_stmt = (
                select(PurchaseOrderLineModel.product_id)
                .join(
                    PurchaseOrderModel,
                    PurchaseOrderLineModel.purchase_order_id == PurchaseOrderModel.id,
                )
                .where(
                    PurchaseOrderLineModel.product_id.in_(chunk),
                    PurchaseOrderModel.delivery_status != cancelled,
                )
                .distinct()
            )
            referenced.update(self._session.scalars(p_stmt).all())
            s_stmt = (
                select(SaleOrderLineModel.product_id)
                .join(SaleOrderModel, SaleOrderLineModel.sale_order_id == SaleOrderModel.id)
                .where(
                    SaleOrderLineModel.product_id.in_(chunk),
                    SaleOrderModel.delivery_status != cancelled,
                )
                .distinct()
            )
            referenced.update(self._session.scalars(s_stmt).all())
            cn_stmt = (
                select(CreditNoteLineModel.product_id)
                .where(CreditNoteLineModel.product_id.in_(chunk))
                .distinct()
            )
            referenced.update(self._session.scalars(cn_stmt).all())
        return referenced

    def delete_many(self, product_ids: list[UUID]) -> None:
        """Borrado masivo set-based: limpia pedidos cancelados de prueba, Kardex y productos."""
        cancelled = OrderDeliveryStatus.CANCELLED.value
        for chunk in _chunks(product_ids):
            p_order_ids = set(
                self._session.scalars(
                    select(PurchaseOrderLineModel.purchase_order_id)
                    .join(PurchaseOrderModel)
                    .where(
                        PurchaseOrderLineModel.product_id.in_(chunk),
                        PurchaseOrderModel.delivery_status == cancelled,
                    )
                ).all()
            )
            if p_order_ids:
                self._session.execute(
                    delete(PurchaseOrderLineModel).where(
                        PurchaseOrderLineModel.product_id.in_(chunk),
                        PurchaseOrderLineModel.purchase_order_id.in_(p_order_ids),
                    )
                )
                still_used = select(PurchaseOrderLineModel.purchase_order_id).distinct()
                self._session.execute(
                    delete(PurchaseOrderModel).where(
                        PurchaseOrderModel.id.in_(p_order_ids),
                        PurchaseOrderModel.id.not_in(still_used),
                    )
                )

            s_order_ids = set(
                self._session.scalars(
                    select(SaleOrderLineModel.sale_order_id)
                    .join(SaleOrderModel)
                    .where(
                        SaleOrderLineModel.product_id.in_(chunk),
                        SaleOrderModel.delivery_status == cancelled,
                    )
                ).all()
            )
            if s_order_ids:
                self._session.execute(
                    delete(SaleOrderLineModel).where(
                        SaleOrderLineModel.product_id.in_(chunk),
                        SaleOrderLineModel.sale_order_id.in_(s_order_ids),
                    )
                )
                still_used_s = select(SaleOrderLineModel.sale_order_id).distinct()
                self._session.execute(
                    delete(SaleOrderModel).where(
                        SaleOrderModel.id.in_(s_order_ids),
                        SaleOrderModel.id.not_in(still_used_s),
                    )
                )

            self._session.execute(
                delete(StockMovementModel).where(StockMovementModel.product_id.in_(chunk))
            )
            self._session.execute(delete(ProductModel).where(ProductModel.id.in_(chunk)))
        self._session.commit()

    def delete(self, product_id: UUID, commit: bool = True) -> None:
        """Elimina el producto limpiando líneas de pedidos cancelados de prueba y su Kardex."""
        cancelled = OrderDeliveryStatus.CANCELLED.value

        cancelled_p_ids = list(
            self._session.scalars(
                select(PurchaseOrderModel.id)
                .join(PurchaseOrderLineModel)
                .where(
                    PurchaseOrderLineModel.product_id == product_id,
                    PurchaseOrderModel.delivery_status == cancelled,
                )
            ).all()
        )
        if cancelled_p_ids:
            self._session.execute(
                delete(PurchaseOrderLineModel).where(
                    PurchaseOrderLineModel.product_id == product_id,
                    PurchaseOrderLineModel.purchase_order_id.in_(cancelled_p_ids),
                )
            )
            for p_oid in set(cancelled_p_ids):
                rem = self._session.scalar(
                    select(func.count())
                    .select_from(PurchaseOrderLineModel)
                    .where(PurchaseOrderLineModel.purchase_order_id == p_oid)
                )
                if (rem or 0) == 0:
                    self._session.execute(
                        delete(PurchaseOrderModel).where(PurchaseOrderModel.id == p_oid)
                    )

        cancelled_s_ids = list(
            self._session.scalars(
                select(SaleOrderModel.id)
                .join(SaleOrderLineModel)
                .where(
                    SaleOrderLineModel.product_id == product_id,
                    SaleOrderModel.delivery_status == cancelled,
                )
            ).all()
        )
        if cancelled_s_ids:
            self._session.execute(
                delete(SaleOrderLineModel).where(
                    SaleOrderLineModel.product_id == product_id,
                    SaleOrderLineModel.sale_order_id.in_(cancelled_s_ids),
                )
            )
            for s_oid in set(cancelled_s_ids):
                rem_s = self._session.scalar(
                    select(func.count())
                    .select_from(SaleOrderLineModel)
                    .where(SaleOrderLineModel.sale_order_id == s_oid)
                )
                if (rem_s or 0) == 0:
                    self._session.execute(
                        delete(SaleOrderModel).where(SaleOrderModel.id == s_oid)
                    )

        self._session.execute(
            delete(StockMovementModel).where(StockMovementModel.product_id == product_id)
        )
        self._session.execute(delete(ProductModel).where(ProductModel.id == product_id))

        if commit:
            self._session.commit()
        else:
            self._session.flush()

    def commit(self) -> None:
        self._session.commit()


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
