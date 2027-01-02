"""Modelos ORM SQLAlchemy 2.0 para customers, sale_orders y sale_order_lines."""

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.entities.sales import Customer, SaleOrder, SaleOrderLine
from app.domain.enums import ArgentineInvoiceType, OrderDeliveryStatus, TaxCondition
from app.infrastructure.db.base import Base


def _ensure_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


class CustomerModel(Base):
    """Tabla customers con nombre obligatorio y datos de contacto opcionales (RF-08)."""

    __tablename__ = "customers"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    address: Mapped[str | None] = mapped_column(String(200), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(60), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    tax_id: Mapped[str | None] = mapped_column(String(20), nullable=True)
    tax_condition: Mapped[str | None] = mapped_column(String(32), nullable=True)
    price_list_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("price_lists.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    def to_entity(self) -> Customer:
        return Customer(
            id=self.id,
            name=self.name,
            city=self.city,
            address=self.address,
            phone=self.phone,
            email=self.email,
            tax_id=self.tax_id,
            tax_condition=TaxCondition(self.tax_condition) if self.tax_condition else None,
            price_list_id=self.price_list_id,
            created_at=_ensure_utc(self.created_at),
        )

    @classmethod
    def from_entity(cls, entity: Customer) -> "CustomerModel":
        return cls(
            id=entity.id,
            name=entity.name,
            city=entity.city,
            address=entity.address,
            phone=entity.phone,
            email=entity.email,
            tax_id=entity.tax_id,
            tax_condition=entity.tax_condition.value if entity.tax_condition else None,
            price_list_id=entity.price_list_id,
            created_at=entity.created_at,
        )


class SaleOrderModel(Base):
    """Tabla sale_orders con descuentos globales, estado de entrega y cobros (RF-09..11)."""

    __tablename__ = "sale_orders"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    order_number: Mapped[str] = mapped_column(
        String(24), unique=True, index=True, nullable=False
    )
    invoice_type: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ArgentineInvoiceType.COMPROBANTE_X.value
    )
    fiscal_voucher_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cae: Mapped[str | None] = mapped_column(String(24), nullable=True)
    cae_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    customer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customers.id", ondelete="RESTRICT"),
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

    lines: Mapped[list["SaleOrderLineModel"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def to_entity(self) -> SaleOrder:
        return SaleOrder(
            id=self.id,
            order_number=self.order_number,
            invoice_type=ArgentineInvoiceType(self.invoice_type),
            fiscal_voucher_number=self.fiscal_voucher_number,
            cae=self.cae,
            cae_due_date=self.cae_due_date,
            customer_id=self.customer_id,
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


class SaleOrderLineModel(Base):
    """Tabla sale_order_lines con precio editable, % descuento y foto de costo (RN-01)."""

    __tablename__ = "sale_order_lines"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    sale_order_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sale_orders.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    product_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        index=True,
        nullable=True,
    )
    description: Mapped[str | None] = mapped_column(String(180), nullable=True)
    is_promo_line: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    discount_percent: Mapped[Decimal] = mapped_column(
        Numeric(6, 2), nullable=False, default=Decimal("0.00")
    )
    unit_cost_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    vat_rate: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("21.00")
    )

    order: Mapped[SaleOrderModel] = relationship(back_populates="lines")

    def to_entity(self) -> SaleOrderLine:
        return SaleOrderLine(
            id=self.id,
            product_id=self.product_id,
            quantity=self.quantity,
            unit_price=Decimal(self.unit_price),
            discount_percent=Decimal(self.discount_percent),
            unit_cost_snapshot=Decimal(self.unit_cost_snapshot),
            vat_rate=Decimal(self.vat_rate),
            description=self.description,
            is_promo_line=self.is_promo_line,
        )
