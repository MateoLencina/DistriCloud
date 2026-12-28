"""DTOs de entrada y salida para Cajas, Categorías de Gastos y Movimientos."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.entities.cash import CashAccount, CashMovement, ExpenseCategory
from app.domain.enums import CashAccountType, CashMovementType


class CreateCashAccountDto(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    account_type: CashAccountType = CashAccountType.DIGITAL_WALLET


class RenameCashAccountDto(BaseModel):
    name: str = Field(min_length=2, max_length=80)


class ToggleCashAccountStatusDto(BaseModel):
    is_active: bool


class CashAccountResponseDto(BaseModel):
    id: UUID
    name: str
    account_type: CashAccountType
    current_balance: Decimal
    is_active: bool
    created_at: datetime

    @classmethod
    def from_entity(cls, account: CashAccount) -> "CashAccountResponseDto":
        return cls(
            id=account.id,
            name=account.name,
            account_type=account.account_type,
            current_balance=account.current_balance,
            is_active=account.is_active,
            created_at=account.created_at,
        )


class CreateExpenseCategoryDto(BaseModel):
    name: str = Field(min_length=2, max_length=80)


class ExpenseCategoryResponseDto(BaseModel):
    id: UUID
    name: str
    created_at: datetime

    @classmethod
    def from_entity(cls, category: ExpenseCategory) -> "ExpenseCategoryResponseDto":
        return cls(id=category.id, name=category.name, created_at=category.created_at)


class RegisterIncomeDto(BaseModel):
    cash_account_id: UUID
    amount: Decimal = Field(gt=Decimal("0"))
    description: str | None = Field(default=None, max_length=255)


class RegisterExpenseDto(BaseModel):
    cash_account_id: UUID
    expense_category_id: UUID
    amount: Decimal = Field(gt=Decimal("0"))
    description: str | None = Field(default=None, max_length=255)


class TransferBetweenAccountsDto(BaseModel):
    from_account_id: UUID
    to_account_id: UUID
    amount: Decimal = Field(gt=Decimal("0"))
    description: str | None = Field(default=None, max_length=255)


class CashMovementResponseDto(BaseModel):
    id: UUID
    cash_account_id: UUID
    cash_account_name: str
    movement_type: CashMovementType
    is_inflow: bool
    amount: Decimal
    resulting_balance: Decimal
    expense_category_id: UUID | None
    expense_category_name: str | None
    purchase_order_id: UUID | None = None
    sale_order_id: UUID | None = None
    description: str | None
    created_by_id: UUID
    occurred_at: datetime

    @classmethod
    def from_entity(
        cls,
        movement: CashMovement,
        cash_account_name: str,
        expense_category_name: str | None = None,
    ) -> "CashMovementResponseDto":
        return cls(
            id=movement.id,
            cash_account_id=movement.cash_account_id,
            cash_account_name=cash_account_name,
            movement_type=movement.movement_type,
            is_inflow=movement.movement_type.is_inflow,
            amount=movement.amount,
            resulting_balance=movement.resulting_balance,
            expense_category_id=movement.expense_category_id,
            expense_category_name=expense_category_name,
            purchase_order_id=movement.purchase_order_id,
            sale_order_id=movement.sale_order_id,
            description=movement.description,
            created_by_id=movement.created_by_id,
            occurred_at=movement.occurred_at,
        )
