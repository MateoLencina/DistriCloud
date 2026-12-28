"""Casos de uso de Cuentas de Caja, Categorías de Gastos y Movimientos (HU-06, RN-04)."""

from uuid import UUID

from app.application.dtos.cash_dto import (
    CashAccountResponseDto,
    CashMovementResponseDto,
    CreateCashAccountDto,
    CreateExpenseCategoryDto,
    ExpenseCategoryResponseDto,
    RegisterExpenseDto,
    RegisterIncomeDto,
    RenameCashAccountDto,
    ToggleCashAccountStatusDto,
    TransferBetweenAccountsDto,
)
from app.application.interfaces.cash_repository import (
    CashAccountRepository,
    CashMovementRepository,
    ExpenseCategoryRepository,
)
from app.domain.entities.cash import CashAccount, CashMovement, ExpenseCategory
from app.domain.enums import CashAccountType, CashMovementType
from app.domain.exceptions import (
    BusinessRuleViolationError,
    DuplicateEntityError,
    NotFoundError,
)

DEFAULT_ACCOUNTS: tuple[tuple[str, CashAccountType], ...] = (
    ("Caja (Efectivo)", CashAccountType.CASH),
    ("Cuenta 1", CashAccountType.DIGITAL_WALLET),
    ("Cuenta 2", CashAccountType.DIGITAL_WALLET),
)

MERCHANDISE_EXPENSE_CATEGORY_NAME = "Compra de Mercadería"

DEFAULT_EXPENSE_CATEGORIES: tuple[str, ...] = (
    MERCHANDISE_EXPENSE_CATEGORY_NAME,
    "Combustible",
    "Fletes",
    "Insumos",
    "Varios",
)


class CashService:
    """Orquesta las 3 cajas del negocio, categorías de gastos y libro diario auditable."""

    def __init__(
        self,
        account_repo: CashAccountRepository,
        expense_category_repo: ExpenseCategoryRepository,
        movement_repo: CashMovementRepository,
    ) -> None:
        self._account_repo = account_repo
        self._expense_category_repo = expense_category_repo
        self._movement_repo = movement_repo

    def ensure_defaults(self) -> None:
        """Crea las 3 cuentas iniciales y categorías base solo si aún no existen."""
        if self._account_repo.count_all() == 0:
            for name, acc_type in DEFAULT_ACCOUNTS:
                self._account_repo.save(
                    CashAccount(name=name, account_type=acc_type),
                    commit=True,
                )

        if self._expense_category_repo.count_all() == 0:
            for cat_name in DEFAULT_EXPENSE_CATEGORIES:
                self._expense_category_repo.save(ExpenseCategory(name=cat_name))
        elif (
            self._expense_category_repo.get_by_name(MERCHANDISE_EXPENSE_CATEGORY_NAME)
            is None
        ):
            self._expense_category_repo.save(
                ExpenseCategory(name=MERCHANDISE_EXPENSE_CATEGORY_NAME)
            )

    def list_accounts(self) -> list[CashAccountResponseDto]:
        self.ensure_defaults()
        return [CashAccountResponseDto.from_entity(a) for a in self._account_repo.list_all()]

    def create_account(self, dto: CreateCashAccountDto) -> CashAccountResponseDto:
        clean_name = dto.name.strip()
        if self._account_repo.get_by_name(clean_name) is not None:
            raise DuplicateEntityError(f"Ya existe una caja o cuenta llamada '{clean_name}'.")
        saved = self._account_repo.save(
            CashAccount(name=clean_name, account_type=dto.account_type),
            commit=True,
        )
        return CashAccountResponseDto.from_entity(saved)

    def rename_account(
        self, account_id: UUID, dto: RenameCashAccountDto
    ) -> CashAccountResponseDto:
        account = self._require_account(account_id)
        clean_name = dto.name.strip()
        by_name = self._account_repo.get_by_name(clean_name)
        if by_name is not None and by_name.id != account.id:
            raise DuplicateEntityError(f"Ya existe otra cuenta llamada '{clean_name}'.")

        account.rename(clean_name)
        saved = self._account_repo.save(account, commit=True)
        return CashAccountResponseDto.from_entity(saved)

    def set_account_status(
        self, account_id: UUID, dto: ToggleCashAccountStatusDto
    ) -> CashAccountResponseDto:
        account = self._require_account(account_id)
        if not dto.is_active:
            active_others = [
                a for a in self._account_repo.list_all() if a.is_active and a.id != account.id
            ]
            if not active_others:
                raise BusinessRuleViolationError(
                    "Debe quedar al menos una caja o cuenta activa en el sistema."
                )
        account.is_active = dto.is_active
        saved = self._account_repo.save(account, commit=True)
        return CashAccountResponseDto.from_entity(saved)

    def list_expense_categories(self) -> list[ExpenseCategoryResponseDto]:
        self.ensure_defaults()
        return [
            ExpenseCategoryResponseDto.from_entity(c)
            for c in self._expense_category_repo.list_all()
        ]

    def create_expense_category(
        self, dto: CreateExpenseCategoryDto
    ) -> ExpenseCategoryResponseDto:
        clean_name = dto.name.strip()
        if self._expense_category_repo.get_by_name(clean_name) is not None:
            raise DuplicateEntityError(
                f"Ya existe una categoría de gasto llamada '{clean_name}'."
            )
        saved = self._expense_category_repo.save(ExpenseCategory(name=clean_name))
        return ExpenseCategoryResponseDto.from_entity(saved)

    def delete_expense_category(self, category_id: UUID) -> None:
        category = self._require_expense_category(category_id)
        if category.name.lower() == MERCHANDISE_EXPENSE_CATEGORY_NAME.lower():
            raise BusinessRuleViolationError(
                "La categoría automática 'Compra de Mercadería' no puede eliminarse."
            )
        self._expense_category_repo.delete(category.id)

    def register_income(
        self, dto: RegisterIncomeDto, actor_id: UUID
    ) -> CashMovementResponseDto:
        account = self._require_account(dto.cash_account_id)
        resulting = account.credit(dto.amount)
        self._account_repo.save(account, commit=False)

        movement = CashMovement(
            cash_account_id=account.id,
            movement_type=CashMovementType.MANUAL_INCOME,
            amount=dto.amount,
            resulting_balance=resulting,
            created_by_id=actor_id,
            description=dto.description or "Ingreso / Carga de saldo",
        )
        saved_mov = self._movement_repo.save(movement, commit=True)
        return CashMovementResponseDto.from_entity(saved_mov, cash_account_name=account.name)

    def register_expense(
        self, dto: RegisterExpenseDto, actor_id: UUID
    ) -> CashMovementResponseDto:
        account = self._require_account(dto.cash_account_id)
        expense_cat = self._require_expense_category(dto.expense_category_id)

        resulting = account.debit(dto.amount)
        self._account_repo.save(account, commit=False)

        movement = CashMovement(
            cash_account_id=account.id,
            movement_type=CashMovementType.OPERATING_EXPENSE,
            amount=dto.amount,
            resulting_balance=resulting,
            created_by_id=actor_id,
            expense_category_id=expense_cat.id,
            description=dto.description,
        )
        saved_mov = self._movement_repo.save(movement, commit=True)
        return CashMovementResponseDto.from_entity(
            saved_mov,
            cash_account_name=account.name,
            expense_category_name=expense_cat.name,
        )

    def transfer_between_accounts(
        self, dto: TransferBetweenAccountsDto, actor_id: UUID
    ) -> list[CashMovementResponseDto]:
        if dto.from_account_id == dto.to_account_id:
            raise BusinessRuleViolationError(
                "La cuenta de origen y la cuenta de destino deben ser distintas."
            )

        origin = self._require_account(dto.from_account_id)
        destination = self._require_account(dto.to_account_id)

        origin_resulting = origin.debit(dto.amount)
        dest_resulting = destination.credit(dto.amount)

        self._account_repo.save(origin, commit=False)
        self._account_repo.save(destination, commit=False)

        clean_desc = dto.description.strip() if dto.description else ""
        note_suffix = f" ({clean_desc})" if clean_desc else ""
        out_mov = self._movement_repo.save(
            CashMovement(
                cash_account_id=origin.id,
                movement_type=CashMovementType.INTERNAL_TRANSFER_OUT,
                amount=dto.amount,
                resulting_balance=origin_resulting,
                created_by_id=actor_id,
                description=f"Transferencia hacia {destination.name}{note_suffix}",
            ),
            commit=False,
        )
        in_mov = self._movement_repo.save(
            CashMovement(
                cash_account_id=destination.id,
                movement_type=CashMovementType.INTERNAL_TRANSFER_IN,
                amount=dto.amount,
                resulting_balance=dest_resulting,
                created_by_id=actor_id,
                description=f"Transferencia desde {origin.name}{note_suffix}",
            ),
            commit=True,
        )

        return [
            CashMovementResponseDto.from_entity(out_mov, cash_account_name=origin.name),
            CashMovementResponseDto.from_entity(in_mov, cash_account_name=destination.name),
        ]

    def list_movements(
        self,
        cash_account_id: UUID | None = None,
        expense_category_id: UUID | None = None,
        expenses_only: bool = False,
    ) -> list[CashMovementResponseDto]:
        self.ensure_defaults()
        accounts_map = {a.id: a.name for a in self._account_repo.list_all()}
        cats = self._expense_category_repo.list_all()
        cats_map = {c.id: c.name for c in cats}
        merch_cat = next(
            (
                c
                for c in cats
                if c.name.lower() == MERCHANDISE_EXPENSE_CATEGORY_NAME.lower()
            ),
            None,
        )

        # Si se filtra por Compra de Mercadería, incluir también pagos históricos sin categoría
        repo_cat_filter = (
            None
            if (merch_cat is not None and expense_category_id == merch_cat.id)
            else expense_category_id
        )
        movements = self._movement_repo.list_all(
            cash_account_id=cash_account_id,
            expense_category_id=repo_cat_filter,
        )

        results: list[CashMovementResponseDto] = []
        for m in movements:
            if expenses_only and m.movement_type not in (
                CashMovementType.OPERATING_EXPENSE,
                CashMovementType.SUPPLIER_PAYMENT,
            ):
                continue

            resolved_cat_id = m.expense_category_id
            resolved_cat_name = (
                cats_map.get(m.expense_category_id)
                if m.expense_category_id is not None
                else None
            )
            if (
                resolved_cat_name is None
                and m.movement_type == CashMovementType.SUPPLIER_PAYMENT
            ):
                resolved_cat_name = MERCHANDISE_EXPENSE_CATEGORY_NAME
                if merch_cat is not None:
                    resolved_cat_id = merch_cat.id

            if expense_category_id is not None and resolved_cat_id != expense_category_id:
                continue

            dto = CashMovementResponseDto.from_entity(
                m,
                cash_account_name=accounts_map.get(m.cash_account_id, "Cuenta"),
                expense_category_name=resolved_cat_name,
            )
            if dto.expense_category_id is None and resolved_cat_id is not None:
                dto.expense_category_id = resolved_cat_id
            results.append(dto)
        return results

    def _require_account(self, account_id: UUID) -> CashAccount:
        account = self._account_repo.get_by_id(account_id)
        if account is None:
            raise NotFoundError("La caja o cuenta seleccionada no existe.")
        return account

    def _require_expense_category(self, category_id: UUID) -> ExpenseCategory:
        category = self._expense_category_repo.get_by_id(category_id)
        if category is None:
            raise NotFoundError("La categoría de gasto seleccionada no existe.")
        return category
