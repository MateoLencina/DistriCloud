"""Pruebas unitarias de Cuentas de Caja, Categorías de Gastos y Movimientos (HU-06)."""

from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.application.dtos.cash_dto import (
    CreateCashAccountDto,
    CreateExpenseCategoryDto,
    RegisterExpenseDto,
    RegisterIncomeDto,
    RenameCashAccountDto,
    TransferBetweenAccountsDto,
)
from app.application.services.cash_service import CashService
from app.domain.entities.cash import CashAccount, CashMovement, ExpenseCategory
from app.domain.enums import CashAccountType
from app.domain.exceptions import (
    BusinessRuleViolationError,
    DuplicateEntityError,
    NotFoundError,
)


class InMemoryCashAccountRepository:
    def __init__(self) -> None:
        self._items: dict[UUID, CashAccount] = {}

    def get_by_id(self, account_id: UUID) -> CashAccount | None:
        return self._items.get(account_id)

    def get_by_name(self, name: str) -> CashAccount | None:
        target = name.strip().lower()
        return next((a for a in self._items.values() if a.name.lower() == target), None)

    def list_all(self) -> list[CashAccount]:
        return list(self._items.values())

    def count_all(self) -> int:
        return len(self._items)

    def save(self, account: CashAccount, commit: bool = True) -> CashAccount:
        _ = commit
        self._items[account.id] = account
        return account


class InMemoryExpenseCategoryRepository:
    def __init__(self) -> None:
        self._items: dict[UUID, ExpenseCategory] = {}

    def get_by_id(self, category_id: UUID) -> ExpenseCategory | None:
        return self._items.get(category_id)

    def get_by_name(self, name: str) -> ExpenseCategory | None:
        target = name.strip().lower()
        return next((c for c in self._items.values() if c.name.lower() == target), None)

    def list_all(self) -> list[ExpenseCategory]:
        return list(self._items.values())

    def count_all(self) -> int:
        return len(self._items)

    def save(self, category: ExpenseCategory) -> ExpenseCategory:
        self._items[category.id] = category
        return category


class InMemoryCashMovementRepository:
    def __init__(self) -> None:
        self._items: list[CashMovement] = []

    def list_all(
        self,
        cash_account_id: UUID | None = None,
        expense_category_id: UUID | None = None,
    ) -> list[CashMovement]:
        res = list(self._items)
        if cash_account_id is not None:
            res = [m for m in res if m.cash_account_id == cash_account_id]
        if expense_category_id is not None:
            res = [m for m in res if m.expense_category_id == expense_category_id]
        return res

    def save(self, movement: CashMovement, commit: bool = True) -> CashMovement:
        _ = commit
        self._items.append(movement)
        return movement


def build_cash_service() -> CashService:
    return CashService(
        account_repo=InMemoryCashAccountRepository(),
        expense_category_repo=InMemoryExpenseCategoryRepository(),
        movement_repo=InMemoryCashMovementRepository(),
    )


def test_default_three_accounts_and_renaming() -> None:
    service = build_cash_service()

    accounts = service.list_accounts()
    names = [a.name for a in accounts]
    assert names == ["Caja (Efectivo)", "Cuenta 1", "Cuenta 2"]

    cuenta_1 = accounts[1]
    renamed = service.rename_account(cuenta_1.id, RenameCashAccountDto(name="MP Mateo"))
    assert renamed.name == "MP Mateo"

    with pytest.raises(DuplicateEntityError):
        service.rename_account(cuenta_1.id, RenameCashAccountDto(name="Cuenta 2"))

    extra = service.create_account(
        CreateCashAccountDto(name="Banco Nación", account_type=CashAccountType.BANK_TRANSFER)
    )
    assert extra.name == "Banco Nación"


def test_income_expense_with_category_and_insufficient_funds() -> None:
    service = build_cash_service()
    actor_id = uuid4()

    accounts = service.list_accounts()
    caja = accounts[0]
    cats = service.list_expense_categories()
    assert len(cats) >= 4

    peajes = service.create_expense_category(CreateExpenseCategoryDto(name="Peajes"))
    with pytest.raises(DuplicateEntityError):
        service.create_expense_category(CreateExpenseCategoryDto(name="peajes"))

    # Ingreso inicial de $50.000 en Caja Efectivo
    inc = service.register_income(
        RegisterIncomeDto(
            cash_account_id=caja.id,
            amount=Decimal("50000.00"),
            description="Saldo inicial efectivo",
        ),
        actor_id=actor_id,
    )
    assert inc.is_inflow is True
    assert inc.resulting_balance == Decimal("50000.00")

    # Gasto de $12.500 en Peajes
    exp = service.register_expense(
        RegisterExpenseDto(
            cash_account_id=caja.id,
            expense_category_id=peajes.id,
            amount=Decimal("12500.00"),
            description="Viaje proveedor",
        ),
        actor_id=actor_id,
    )
    assert exp.is_inflow is False
    assert exp.expense_category_name == "Peajes"
    assert exp.resulting_balance == Decimal("37500.00")

    # Gasto mayor al saldo disponible: permitido, deja saldo negativo (-$2.500,00)
    overdraft_exp = service.register_expense(
        RegisterExpenseDto(
            cash_account_id=caja.id,
            expense_category_id=peajes.id,
            amount=Decimal("40000.00"),
            description="Adelanto puesto por socio",
        ),
        actor_id=actor_id,
    )
    assert overdraft_exp.resulting_balance == Decimal("-2500.00")


def test_atomic_transfer_between_accounts_and_validations() -> None:
    service = build_cash_service()
    actor_id = uuid4()

    caja, cuenta_1, _ = service.list_accounts()
    service.register_income(
        RegisterIncomeDto(cash_account_id=caja.id, amount=Decimal("30000.00")),
        actor_id=actor_id,
    )

    with pytest.raises(BusinessRuleViolationError):
        service.transfer_between_accounts(
            TransferBetweenAccountsDto(
                from_account_id=caja.id,
                to_account_id=caja.id,
                amount=Decimal("5000.00"),
            ),
            actor_id=actor_id,
        )

    movements = service.transfer_between_accounts(
        TransferBetweenAccountsDto(
            from_account_id=caja.id,
            to_account_id=cuenta_1.id,
            amount=Decimal("10000.00"),
            description="Depósito MP",
        ),
        actor_id=actor_id,
    )
    assert len(movements) == 2
    assert movements[0].resulting_balance == Decimal("20000.00")
    assert movements[1].resulting_balance == Decimal("10000.00")
    assert len(service.list_movements(cash_account_id=cuenta_1.id)) == 1

    with pytest.raises(NotFoundError):
        service.rename_account(uuid4(), RenameCashAccountDto(name="Inexistente"))
