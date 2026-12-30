"""Pruebas unitarias de Cuentas Financieras dinámicas, ABM, 8 modalidades y Movimientos (#52)."""

from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.application.dtos.cash_dto import (
    CreateCashAccountDto,
    CreateExpenseCategoryDto,
    RegisterExpenseDto,
    RegisterIncomeDto,
    ToggleCashAccountStatusDto,
    TransferBetweenAccountsDto,
    UpdateCashAccountDto,
)
from app.application.services.cash_service import CashService
from app.domain.entities.cash import CashAccount, CashMovement, ExpenseCategory
from app.domain.enums import CashAccountType
from app.domain.exceptions import (
    BusinessRuleViolationError,
    DuplicateEntityError,
    NotFoundError,
)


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


class InMemoryCashAccountRepository:
    def __init__(
        self, movement_repo: InMemoryCashMovementRepository | None = None
    ) -> None:
        self._items: dict[UUID, CashAccount] = {}
        self._movement_repo = movement_repo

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

    def has_movements(self, account_id: UUID) -> bool:
        if self._movement_repo is None:
            return False
        return any(m.cash_account_id == account_id for m in self._movement_repo.list_all())

    def account_ids_with_movements(self) -> set[UUID]:
        if self._movement_repo is None:
            return set()
        return {m.cash_account_id for m in self._movement_repo.list_all()}

    def delete(self, account_id: UUID) -> None:
        self._items.pop(account_id, None)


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

    def delete(self, category_id: UUID) -> None:
        self._items.pop(category_id, None)


def build_cash_service() -> CashService:
    mov_repo = InMemoryCashMovementRepository()
    return CashService(
        account_repo=InMemoryCashAccountRepository(mov_repo),
        expense_category_repo=InMemoryExpenseCategoryRepository(),
        movement_repo=mov_repo,
    )


def test_zero_default_accounts_full_abm_and_eight_account_types() -> None:
    service = build_cash_service()

    # 1. Instalación limpia arranca con 0 cuentas precreadas
    assert service.list_accounts() == []

    # 2. Crear cuentas de los 8 tipos universales + compatibilidad BANK_TRANSFER
    all_types = [
        CashAccountType.CASH,
        CashAccountType.DIGITAL_WALLET,
        CashAccountType.BANK_ACCOUNT,
        CashAccountType.CHECKS,
        CashAccountType.CARD_POS,
        CashAccountType.SAVINGS_RESERVE,
        CashAccountType.CRYPTO,
        CashAccountType.OTHER,
    ]
    created = [
        service.create_account(
            CreateCashAccountDto(
                name=f"Cuenta {t.value}",
                account_type=t,
                details=f"Detalle {t.value}",
            )
        )
        for t in all_types
    ]
    assert len(created) == 8
    assert CashAccountType("BANK_TRANSFER") == CashAccountType.BANK_ACCOUNT

    # 3. Editar nombre, tipo y detalle/Alias/CBU
    target = created[1]
    updated = service.update_account(
        target.id,
        UpdateCashAccountDto(
            name="Mercado Pago Principal",
            account_type=CashAccountType.DIGITAL_WALLET,
            details="Alias: distri.mp • CVU 00000031",
        ),
    )
    assert updated.name == "Mercado Pago Principal"
    assert updated.details == "Alias: distri.mp • CVU 00000031"

    with pytest.raises(DuplicateEntityError):
        service.update_account(
            target.id,
            UpdateCashAccountDto(name=created[0].name),
        )

    # 4. Eliminar físicamente una cuenta sin movimientos funciona
    unused = created[7]
    service.delete_account(unused.id)
    assert len(service.list_accounts()) == 7


def test_delete_blocked_when_has_movements_and_archive_allowed() -> None:
    service = build_cash_service()
    actor_id = uuid4()

    caja = service.create_account(
        CreateCashAccountDto(name="Caja Mostrador", account_type=CashAccountType.CASH)
    )
    cats = service.list_expense_categories()
    assert len(cats) >= 4

    peajes = service.create_expense_category(CreateExpenseCategoryDto(name="Peajes"))
    with pytest.raises(DuplicateEntityError):
        service.create_expense_category(CreateExpenseCategoryDto(name="peajes"))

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

    # Con movimientos registrados, has_movements=True y delete_account queda bloqueado
    listed = service.list_accounts()
    assert listed[0].has_movements is True
    with pytest.raises(BusinessRuleViolationError):
        service.delete_account(caja.id)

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
    assert exp.resulting_balance == Decimal("37500.00")

    # Archivar incluso si es la única cuenta activa está permitido y bloquea nuevos movimientos
    archived = service.set_account_status(caja.id, ToggleCashAccountStatusDto(is_active=False))
    assert archived.is_active is False

    with pytest.raises(BusinessRuleViolationError):
        service.register_income(
            RegisterIncomeDto(cash_account_id=caja.id, amount=Decimal("1000.00")),
            actor_id=actor_id,
        )


def test_atomic_transfer_between_accounts_and_validations() -> None:
    service = build_cash_service()
    actor_id = uuid4()

    caja = service.create_account(
        CreateCashAccountDto(name="Caja Fuerte", account_type=CashAccountType.CASH)
    )
    banco = service.create_account(
        CreateCashAccountDto(
            name="Banco Nación CC",
            account_type=CashAccountType.BANK_ACCOUNT,
            details="CBU 01100000000000",
        )
    )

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
            to_account_id=banco.id,
            amount=Decimal("10000.00"),
            description="Depósito bancario",
        ),
        actor_id=actor_id,
    )
    assert len(movements) == 2
    assert movements[0].resulting_balance == Decimal("20000.00")
    assert movements[1].resulting_balance == Decimal("10000.00")
    assert len(service.list_movements(cash_account_id=banco.id)) == 1

    with pytest.raises(NotFoundError):
        service.update_account(uuid4(), UpdateCashAccountDto(name="Inexistente"))
