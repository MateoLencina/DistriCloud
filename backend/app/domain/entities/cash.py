"""Entidades de Dominio para Cuentas de Caja, Categorías de Gastos y Movimientos (HU-06)."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from app.domain.entities.catalog import quantize_money
from app.domain.enums import CashAccountType, CashMovementType
from app.domain.exceptions import BusinessRuleViolationError, InsufficientFundsError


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
    """Cuenta o Caja de dinero (Efectivo, Mercado Pago, Banco) con nombre editable (RF-12)."""

    name: str
    account_type: CashAccountType
    current_balance: Decimal = Decimal("0.00")
    is_active: bool = True
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        if len(self.name) < 2:
            raise BusinessRuleViolationError(
                "El nombre de la caja o cuenta debe tener al menos 2 caracteres."
            )
        self.current_balance = quantize_money(Decimal(self.current_balance))
        if self.current_balance < Decimal("0.00"):
            raise BusinessRuleViolationError("El saldo de una caja no puede ser negativo.")

    def rename(self, new_name: str) -> None:
        cleaned = new_name.strip()
        if len(cleaned) < 2:
            raise BusinessRuleViolationError(
                "El nuevo nombre de la cuenta debe tener al menos 2 caracteres."
            )
        self.name = cleaned

    def credit(self, amount: Decimal) -> Decimal:
        """Acredita (suma) dinero en la cuenta validando importe positivo (RN-04)."""
        clean_amount = quantize_money(Decimal(amount))
        if clean_amount <= Decimal("0.00"):
            raise BusinessRuleViolationError("El monto a ingresar debe ser mayor a cero.")
        self.current_balance = quantize_money(self.current_balance + clean_amount)
        return self.current_balance

    def debit(self, amount: Decimal) -> Decimal:
        """Debita (resta) dinero de la cuenta impidiendo saldos negativos (RN-04)."""
        clean_amount = quantize_money(Decimal(amount))
        if clean_amount <= Decimal("0.00"):
            raise BusinessRuleViolationError("El monto a retirar debe ser mayor a cero.")
        if clean_amount > self.current_balance:
            raise InsufficientFundsError(
                account_name=self.name,
                requested=clean_amount,
                available=self.current_balance,
            )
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
        if self.resulting_balance < Decimal("0.00"):
            raise BusinessRuleViolationError(
                "El saldo resultante del movimiento no puede ser negativo."
            )
        if self.description is not None:
            self.description = self.description.strip() or None
