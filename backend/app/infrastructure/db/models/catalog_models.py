"""Modelos ORM SQLAlchemy 2.0 para categories, products y stock_movements."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.entities.catalog import Category, Product, StockMovement
from app.domain.enums import StockMovementType
from app.infrastructure.db.base import Base


def _ensure_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


class CategoryModel(Base):
    """Tabla categories en PostgreSQL con soporte jerárquico de subcategorías (#62)."""

    __tablename__ = "categories"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    parent_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("categories.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    def to_entity(self) -> Category:
        return Category(
            id=self.id,
            name=self.name,
            parent_id=self.parent_id,
            created_at=_ensure_utc(self.created_at),
        )

    @classmethod
    def from_entity(cls, entity: Category) -> "CategoryModel":
        return cls(
            id=entity.id,
            name=entity.name,
            parent_id=entity.parent_id,
            created_at=entity.created_at,
        )


class ProductModel(Base):
    """Tabla products con doble costo comparativo y categoría opcional (RF-03, RN-04)."""

    __tablename__ = "products"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(140), index=True, nullable=False)
    category_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("categories.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    current_stock: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_price_1: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    cost_price_2: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    margin_percent: Mapped[Decimal] = mapped_column(
        Numeric(8, 2), nullable=False, default=Decimal("0.00")
    )
    sale_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    vat_rate: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("21.00")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    def to_entity(self) -> Product:
        return Product(
            id=self.id,
            code=self.code,
            name=self.name,
            category_id=self.category_id,
            current_stock=self.current_stock,
            cost_price_1=Decimal(self.cost_price_1),
            cost_price_2=Decimal(self.cost_price_2) if self.cost_price_2 is not None else None,
            margin_percent=Decimal(self.margin_percent),
            sale_price=Decimal(self.sale_price),
            vat_rate=Decimal(self.vat_rate),
            is_active=self.is_active,
            created_at=_ensure_utc(self.created_at),
        )

    @classmethod
    def from_entity(cls, entity: Product) -> "ProductModel":
        assert entity.sale_price is not None
        return cls(
            id=entity.id,
            code=entity.code,
            name=entity.name,
            category_id=entity.category_id,
            current_stock=entity.current_stock,
            cost_price_1=entity.cost_price_1,
            cost_price_2=entity.cost_price_2,
            margin_percent=entity.margin_percent,
            sale_price=entity.sale_price,
            vat_rate=entity.vat_rate,
            is_active=entity.is_active,
            created_at=entity.created_at,
        )


class StockMovementModel(Base):
    """Tabla stock_movements para auditoría completa de entradas y salidas (Kardex)."""

    __tablename__ = "stock_movements"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    movement_type: Mapped[str] = mapped_column(String(32), nullable=False)
    quantity_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    resulting_stock: Mapped[int] = mapped_column(Integer, nullable=False)
    created_by_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    def to_entity(self) -> StockMovement:
        return StockMovement(
            id=self.id,
            product_id=self.product_id,
            movement_type=StockMovementType(self.movement_type),
            quantity_delta=self.quantity_delta,
            resulting_stock=self.resulting_stock,
            created_by_id=self.created_by_id,
            notes=self.notes,
            occurred_at=_ensure_utc(self.occurred_at),
        )

    @classmethod
    def from_entity(cls, entity: StockMovement) -> "StockMovementModel":
        return cls(
            id=entity.id,
            product_id=entity.product_id,
            movement_type=entity.movement_type.value,
            quantity_delta=entity.quantity_delta,
            resulting_stock=entity.resulting_stock,
            created_by_id=entity.created_by_id,
            notes=entity.notes,
            occurred_at=entity.occurred_at,
        )
