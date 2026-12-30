"""Entidades de Dominio para Cuentas de Caja, Categorías de Gastos y Movimientos (HU-06)."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from app.domain.entities.catalog import quantize_money
from app.domain.enums import CashAccountType, CashMovementType
from app.domain.exceptions import BusinessRuleViolationError


@dataclass
class ExpenseCategory:
    """Categoría configurable para clasificar en qué se gasta el dinero (RF-13)."""

    name: str
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        if len(self.name) < 2:
            raise BusinessRuleViolationError(
                "El nombre de la categoría de gasto debe tener al menos 2 caracteres."
            )


@dataclass
class CashAccount:
    """Cuenta o Diario financiero dinámico con nombre, tipo y detalle editables (#52)."""

    name: str
    account_type: CashAccountType
    current_balance: Decimal = Decimal("0.00")
    details: str | None = None
    is_active: bool = True
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        if len(self.name) < 2:
            raise BusinessRuleViolationError(
                "El nombre de la caja o cuenta debe tener al menos 2 caracteres."
            )
        self.account_type = CashAccountType(self.account_type)
        self.details = (
            self.details.strip()[:200] if self.details and self.details.strip() else None
        )
        self.current_balance = quantize_money(Decimal(self.current_balance))

    def update_details(
        self,
        new_name: str,
        account_type: CashAccountType | None = None,
        details: str | None = None,
        *,
        update_details_field: bool = False,
    ) -> None:
        cleaned = new_name.strip()
        if len(cleaned) < 2:
            raise BusinessRuleViolationError(
                "El nuevo nombre de la cuenta debe tener al menos 2 caracteres."
            )
        self.name = cleaned
        if account_type is not None:
            self.account_type = CashAccountType(account_type)
        if update_details_field:
            self.details = details.strip()[:200] if details and details.strip() else None

    def rename(self, new_name: str) -> None:
        self.update_details(new_name)

    def credit(self, amount: Decimal) -> Decimal:
        """Acredita (suma) dinero en la cuenta validando importe positivo (RN-04)."""
        clean_amount = quantize_money(Decimal(amount))
        if clean_amount <= Decimal("0.00"):
            raise BusinessRuleViolationError("El monto a ingresar debe ser mayor a cero.")
        self.current_balance = quantize_money(self.current_balance + clean_amount)
        return self.current_balance

    def debit(self, amount: Decimal) -> Decimal:
        """Debita (resta) dinero permitiendo saldo negativo si un socio adelanta o queda deuda."""
        clean_amount = quantize_money(Decimal(amount))
        if clean_amount <= Decimal("0.00"):
            raise BusinessRuleViolationError("El monto a retirar debe ser mayor a cero.")
        self.current_balance = quantize_money(self.current_balance - clean_amount)
        return self.current_balance


@dataclass
class CashMovement:
    """Asiento inmutable en el libro diario de Cajas (ingresos, gastos, transferencias)."""

    cash_account_id: UUID
    movement_type: CashMovementType
    amount: Decimal
    resulting_balance: Decimal
    created_by_id: UUID
    expense_category_id: UUID | None = None
    purchase_order_id: UUID | None = None
    sale_order_id: UUID | None = None
    customer_id: UUID | None = None
    supplier_id: UUID | None = None
    description: str | None = None
    id: UUID = field(default_factory=uuid4)
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        self.amount = quantize_money(Decimal(self.amount))
        self.resulting_balance = quantize_money(Decimal(self.resulting_balance))

        if self.amount <= Decimal("0.00"):
            raise BusinessRuleViolationError(
                "El importe del movimiento de caja debe ser mayor a cero."
            )
        if self.description is not None:
            self.description = self.description.strip() or None
