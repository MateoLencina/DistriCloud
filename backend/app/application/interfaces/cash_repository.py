"""Contratos de persistencia para Cajas, Categorías de Gastos y Movimientos Monetarios."""

from typing import Protocol
from uuid import UUID

from app.domain.entities.cash import CashAccount, CashMovement, ExpenseCategory


class CashAccountRepository(Protocol):
    def get_by_id(self, account_id: UUID) -> CashAccount | None: ...

    def get_by_name(self, name: str) -> CashAccount | None: ...

    def list_all(self) -> list[CashAccount]: ...

    def count_all(self) -> int: ...

    def save(self, account: CashAccount, commit: bool = True) -> CashAccount: ...


class ExpenseCategoryRepository(Protocol):
    def get_by_id(self, category_id: UUID) -> ExpenseCategory | None: ...

    def get_by_name(self, name: str) -> ExpenseCategory | None: ...

    def list_all(self) -> list[ExpenseCategory]: ...

    def count_all(self) -> int: ...

    def save(self, category: ExpenseCategory) -> ExpenseCategory: ...


class CashMovementRepository(Protocol):
    def list_all(
        self,
        cash_account_id: UUID | None = None,
        expense_category_id: UUID | None = None,
    ) -> list[CashMovement]: ...

    def save(self, movement: CashMovement, commit: bool = True) -> CashMovement: ...
