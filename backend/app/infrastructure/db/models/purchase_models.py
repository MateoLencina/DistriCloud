"""Modelos ORM SQLAlchemy 2.0 para suppliers, purchase_orders y purchase_order_lines."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.entities.purchases import PurchaseOrder, PurchaseOrderLine, Supplier
from app.domain.enums import ArgentineInvoiceType, OrderDeliveryStatus, TaxCondition
from app.infrastructure.db.base import Base


def _ensure_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


class SupplierModel(Base):
    """Tabla suppliers (únicamente nombre obligatorio, RF-05)."""

    __tablename__ = "suppliers"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    tax_id: Mapped[str | None] = mapped_column(String(20), nullable=True)
    tax_condition: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    def to_entity(self) -> Supplier:
        return Supplier(
            id=self.id,
            name=self.name,
            city=self.city,
            tax_id=self.tax_id,
            tax_condition=TaxCondition(self.tax_condition) if self.tax_condition else None,
            created_at=_ensure_utc(self.created_at),
        )

    @classmethod
    def from_entity(cls, entity: Supplier) -> "SupplierModel":
        return cls(
            id=entity.id,
            name=entity.name,
            city=entity.city,
            tax_id=entity.tax_id,
            tax_condition=entity.tax_condition.value if entity.tax_condition else None,
            created_at=entity.created_at,
        )


class PurchaseOrderModel(Base):
    """Tabla purchase_orders con estado de entrega, descuentos y pagos acumulados."""

    __tablename__ = "purchase_orders"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    order_number: Mapped[str] = mapped_column(
        String(24), unique=True, index=True, nullable=False
    )
    invoice_type: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ArgentineInvoiceType.COMPROBANTE_X.value
    )
    supplier_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("suppliers.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    delivery_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=OrderDeliveryStatus.DRAFT.value,
    )
    subtotal_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    global_discount_percent: Mapped[Decimal] = mapped_column(
        Numeric(6, 2), nullable=False, default=Decimal("0.00")
    )
    global_discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    paid_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_by_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    lines: Mapped[list["PurchaseOrderLineModel"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def to_entity(self) -> PurchaseOrder:
        return PurchaseOrder(
            id=self.id,
            order_number=self.order_number,
            invoice_type=ArgentineInvoiceType(self.invoice_type),
            supplier_id=self.supplier_id,
            lines=[line.to_entity() for line in self.lines],
            created_by_id=self.created_by_id,
            global_discount_percent=Decimal(self.global_discount_percent),
            global_discount_amount=Decimal(self.global_discount_amount),
            delivery_status=OrderDeliveryStatus(self.delivery_status),
            paid_amount=Decimal(self.paid_amount),
            notes=self.notes,
            created_at=_ensure_utc(self.created_at),
            delivered_at=_ensure_utc(self.delivered_at) if self.delivered_at else None,
        )


class PurchaseOrderLineModel(Base):
    """Tabla purchase_order_lines con costo unitario y % descuento por línea."""

    __tablename__ = "purchase_order_lines"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    purchase_order_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("purchase_orders.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    discount_percent: Mapped[Decimal] = mapped_column(
        Numeric(6, 2), nullable=False, default=Decimal("0.00")
    )
    vat_rate: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("21.00")
    )

    order: Mapped[PurchaseOrderModel] = relationship(back_populates="lines")

    def to_entity(self) -> PurchaseOrderLine:
        return PurchaseOrderLine(
            id=self.id,
            product_id=self.product_id,
            quantity=self.quantity,
            unit_cost=Decimal(self.unit_cost),
            discount_percent=Decimal(self.discount_percent),
            vat_rate=Decimal(self.vat_rate),
        )
