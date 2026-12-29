"""Modelos ORM SQLAlchemy 2.0 para credit_notes y credit_note_lines (#50)."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.entities.accounts import CreditNote, CreditNoteLine
from app.domain.enums import CreditSettlementMode, OrderType
from app.infrastructure.db.base import Base


def _ensure_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


class CreditNoteModel(Base):
    """Tabla credit_notes para devoluciones y notas de crédito de venta o compra."""

    __tablename__ = "credit_notes"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    credit_note_number: Mapped[str] = mapped_column(
        String(24), unique=True, index=True, nullable=False
    )
    order_type: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    customer_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customers.id", ondelete="RESTRICT"),
        index=True,
        nullable=True,
    )
    supplier_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("suppliers.id", ondelete="RESTRICT"),
        index=True,
        nullable=True,
    )
    sale_order_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sale_orders.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    purchase_order_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("purchase_orders.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    settlement_mode: Mapped[str] = mapped_column(
        String(24), nullable=False, default=CreditSettlementMode.ACCOUNT_CREDIT.value
    )
    restock_items: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    applied_to_debt_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    cash_refund_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    cash_account_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cash_accounts.id", ondelete="SET NULL"),
        nullable=True,
    )
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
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

    lines: Mapped[list["CreditNoteLineModel"]] = relationship(
        back_populates="credit_note",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def to_entity(self) -> CreditNote:
        return CreditNote(
            id=self.id,
            credit_note_number=self.credit_note_number,
            order_type=OrderType(self.order_type),
            customer_id=self.customer_id,
            supplier_id=self.supplier_id,
            sale_order_id=self.sale_order_id,
            purchase_order_id=self.purchase_order_id,
            settlement_mode=CreditSettlementMode(self.settlement_mode),
            restock_items=self.restock_items,
            applied_to_debt_amount=Decimal(self.applied_to_debt_amount),
            cash_refund_amount=Decimal(self.cash_refund_amount),
            cash_account_id=self.cash_account_id,
            reason=self.reason,
            created_by_id=self.created_by_id,
            created_at=_ensure_utc(self.created_at),
            lines=[line.to_entity() for line in self.lines],
        )


class CreditNoteLineModel(Base):
    """Tabla credit_note_lines con cantidades e importes devueltos por producto."""

    __tablename__ = "credit_note_lines"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    credit_note_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("credit_notes.id", ondelete="CASCADE"),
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
    unit_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    unit_cost_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )

    credit_note: Mapped[CreditNoteModel] = relationship(back_populates="lines")

    def to_entity(self) -> CreditNoteLine:
        return CreditNoteLine(
            id=self.id,
            product_id=self.product_id,
            quantity=self.quantity,
            unit_amount=Decimal(self.unit_amount),
            unit_cost_snapshot=Decimal(self.unit_cost_snapshot),
        )
