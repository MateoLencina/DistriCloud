"""Implementación SQLAlchemy 2.0 de repositorios de Cajas, Categorías de Gastos y Movimientos."""

from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.domain.entities.cash import CashAccount, CashMovement, ExpenseCategory
from app.infrastructure.db.models.account_models import CreditNoteModel
from app.infrastructure.db.models.cash_models import (
    CashAccountModel,
    CashMovementModel,
    ExpenseCategoryModel,
)
from app.infrastructure.db.models.settings_models import SystemSettingsModel


class SqlAlchemyCashAccountRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, account_id: UUID) -> CashAccount | None:
        model = self._session.get(CashAccountModel, account_id)
        return model.to_entity() if model is not None else None

    def get_by_name(self, name: str) -> CashAccount | None:
        stmt = select(CashAccountModel).where(
            func.lower(CashAccountModel.name) == name.strip().lower()
        )
        model = self._session.scalar(stmt)
        return model.to_entity() if model is not None else None

    def list_all(self) -> list[CashAccount]:
        stmt = select(CashAccountModel).order_by(CashAccountModel.created_at.asc())
        return [m.to_entity() for m in self._session.scalars(stmt).all()]

    def count_all(self) -> int:
        stmt = select(func.count()).select_from(CashAccountModel)
        return int(self._session.scalar(stmt) or 0)

    def save(self, account: CashAccount, commit: bool = True) -> CashAccount:
        existing = self._session.get(CashAccountModel, account.id)
        if existing is None:
            model = CashAccountModel.from_entity(account)
            self._session.add(model)
        else:
            existing.name = account.name
            existing.account_type = account.account_type.value
            existing.details = account.details
            existing.current_balance = account.current_balance
            existing.is_active = account.is_active
            model = existing

        if commit:
            self._session.commit()
            self._session.refresh(model)
        else:
            self._session.flush()
        return model.to_entity()

    def has_movements(self, account_id: UUID) -> bool:
        stmt = (
            select(func.count())
            .select_from(CashMovementModel)
            .where(CashMovementModel.cash_account_id == account_id)
        )
        return int(self._session.scalar(stmt) or 0) > 0

    def account_ids_with_movements(self) -> set[UUID]:
        stmt = select(CashMovementModel.cash_account_id).distinct()
        return set(self._session.scalars(stmt).all())

    def delete(self, account_id: UUID) -> None:
        self._session.execute(
            update(SystemSettingsModel)
            .where(SystemSettingsModel.default_cash_account_id == account_id)
            .values(default_cash_account_id=None)
        )
        self._session.execute(
            update(CreditNoteModel)
            .where(CreditNoteModel.cash_account_id == account_id)
            .values(cash_account_id=None)
        )
        self._session.execute(
            delete(CashAccountModel).where(CashAccountModel.id == account_id)
        )
        self._session.commit()


class SqlAlchemyExpenseCategoryRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, category_id: UUID) -> ExpenseCategory | None:
        model = self._session.get(ExpenseCategoryModel, category_id)
        return model.to_entity() if model is not None else None

    def get_by_name(self, name: str) -> ExpenseCategory | None:
        stmt = select(ExpenseCategoryModel).where(
            func.lower(ExpenseCategoryModel.name) == name.strip().lower()
        )
        model = self._session.scalar(stmt)
        return model.to_entity() if model is not None else None

    def list_all(self) -> list[ExpenseCategory]:
        stmt = select(ExpenseCategoryModel).order_by(ExpenseCategoryModel.name.asc())
        return [m.to_entity() for m in self._session.scalars(stmt).all()]

    def count_all(self) -> int:
        stmt = select(func.count()).select_from(ExpenseCategoryModel)
        return int(self._session.scalar(stmt) or 0)

    def save(self, category: ExpenseCategory) -> ExpenseCategory:
        model = ExpenseCategoryModel.from_entity(category)
        self._session.add(model)
        self._session.commit()
        self._session.refresh(model)
        return model.to_entity()

    def delete(self, category_id: UUID) -> None:
        self._session.execute(
            update(CashMovementModel)
            .where(CashMovementModel.expense_category_id == category_id)
            .values(expense_category_id=None)
        )
        self._session.execute(
            delete(ExpenseCategoryModel).where(ExpenseCategoryModel.id == category_id)
        )
        self._session.commit()


class SqlAlchemyCashMovementRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, movement_id: UUID) -> CashMovement | None:
        model = self._session.get(CashMovementModel, movement_id)
        return model.to_entity() if model is not None else None

    def list_all(
        self,
        cash_account_id: UUID | None = None,
        expense_category_id: UUID | None = None,
    ) -> list[CashMovement]:
        stmt = select(CashMovementModel)
        if cash_account_id is not None:
            stmt = stmt.where(CashMovementModel.cash_account_id == cash_account_id)
        if expense_category_id is not None:
            stmt = stmt.where(CashMovementModel.expense_category_id == expense_category_id)
        stmt = stmt.order_by(CashMovementModel.occurred_at.desc())
        return [m.to_entity() for m in self._session.scalars(stmt).all()]

    def save(self, movement: CashMovement, commit: bool = True) -> CashMovement:
        model = CashMovementModel.from_entity(movement)
        self._session.add(model)
        if commit:
            self._session.commit()
            self._session.refresh(model)
        else:
            self._session.flush()
        return model.to_entity()

    def delete(self, movement_id: UUID, commit: bool = True) -> None:
        self._session.execute(
            delete(CashMovementModel).where(CashMovementModel.id == movement_id)
        )
        if commit:
            self._session.commit()
        else:
            self._session.flush()
