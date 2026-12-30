"""Modelos ORM SQLAlchemy 2.0 para cash_accounts, expense_categories y cash_movements."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, Numeric, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.entities.cash import CashAccount, CashMovement, ExpenseCategory
from app.domain.enums import CashAccountType, CashMovementType
from app.infrastructure.db.base import Base


def _ensure_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


class CashAccountModel(Base):
    """Tabla cash_accounts para Efectivo y cuentas digitales renombrables (RF-12)."""

    __tablename__ = "cash_accounts"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    account_type: Mapped[str] = mapped_column(String(32), nullable=False)
    details: Mapped[str | None] = mapped_column(String(200), nullable=True)
    current_balance: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("0.00")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    def to_entity(self) -> CashAccount:
        return CashAccount(
            id=self.id,
            name=self.name,
            account_type=CashAccountType(self.account_type),
            details=self.details,
            current_balance=Decimal(self.current_balance),
            is_active=self.is_active,
            created_at=_ensure_utc(self.created_at),
        )

    @classmethod
    def from_entity(cls, entity: CashAccount) -> "CashAccountModel":
        return cls(
            id=entity.id,
            name=entity.name,
            account_type=entity.account_type.value,
            details=entity.details,
            current_balance=entity.current_balance,
            is_active=entity.is_active,
            created_at=entity.created_at,
        )


class ExpenseCategoryModel(Base):
    """Tabla expense_categories para clasificar gastos operativos (RF-13)."""

    __tablename__ = "expense_categories"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    def to_entity(self) -> ExpenseCategory:
        return ExpenseCategory(
            id=self.id,
            name=self.name,
            created_at=_ensure_utc(self.created_at),
        )

    @classmethod
    def from_entity(cls, entity: ExpenseCategory) -> "ExpenseCategoryModel":
        return cls(
            id=entity.id,
            name=entity.name,
            created_at=entity.created_at,
        )


class CashMovementModel(Base):
    """Tabla cash_movements para auditoría monetaria de ingresos, gastos y transferencias."""

    __tablename__ = "cash_movements"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    cash_account_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cash_accounts.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    movement_type: Mapped[str] = mapped_column(String(32), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    resulting_balance: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    expense_category_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("expense_categories.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    purchase_order_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("purchase_orders.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    sale_order_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sale_orders.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    customer_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customers.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    supplier_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("suppliers.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_by_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    def to_entity(self) -> CashMovement:
        return CashMovement(
            id=self.id,
            cash_account_id=self.cash_account_id,
            movement_type=CashMovementType(self.movement_type),
            amount=Decimal(self.amount),
            resulting_balance=Decimal(self.resulting_balance),
            expense_category_id=self.expense_category_id,
            purchase_order_id=self.purchase_order_id,
            sale_order_id=self.sale_order_id,
            customer_id=self.customer_id,
            supplier_id=self.supplier_id,
            description=self.description,
            created_by_id=self.created_by_id,
            occurred_at=_ensure_utc(self.occurred_at),
        )

    @classmethod
    def from_entity(cls, entity: CashMovement) -> "CashMovementModel":
        return cls(
            id=entity.id,
            cash_account_id=entity.cash_account_id,
            movement_type=entity.movement_type.value,
            amount=entity.amount,
            resulting_balance=entity.resulting_balance,
            expense_category_id=entity.expense_category_id,
            purchase_order_id=entity.purchase_order_id,
            sale_order_id=entity.sale_order_id,
            customer_id=entity.customer_id,
            supplier_id=entity.supplier_id,
            description=entity.description,
            created_by_id=entity.created_by_id,
            occurred_at=entity.occurred_at,
        )
