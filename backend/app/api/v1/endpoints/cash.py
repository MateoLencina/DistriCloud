"""Endpoints REST protegidos para Cuentas de Caja, Categorías de Gastos y Movimientos."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CashServiceDep, CurrentUserDep
from app.application.dtos.cash_dto import (
    CashAccountResponseDto,
    CashMovementResponseDto,
    CreateCashAccountDto,
    CreateExpenseCategoryDto,
    ExpenseCategoryResponseDto,
    RegisterExpenseDto,
    RegisterIncomeDto,
    ToggleCashAccountStatusDto,
    TransferBetweenAccountsDto,
    UpdateCashAccountDto,
)

router = APIRouter(tags=["Cash & Expenses"])


@router.get(
    "/cash-accounts",
    response_model=list[CashAccountResponseDto],
    summary="Listar las cajas y cuentas configuradas por el negocio",
)
def list_cash_accounts(
    _current_user: CurrentUserDep,
    service: CashServiceDep,
) -> list[CashAccountResponseDto]:
    return service.list_accounts()


@router.post(
    "/cash-accounts",
    response_model=CashAccountResponseDto,
    status_code=status.HTTP_201_CREATED,
    summary="Crear una nueva caja o cuenta financiera",
)
def create_cash_account(
    payload: CreateCashAccountDto,
    _current_user: CurrentUserDep,
    service: CashServiceDep,
) -> CashAccountResponseDto:
    return service.create_account(payload)


@router.put(
    "/cash-accounts/{account_id}",
    response_model=CashAccountResponseDto,
    summary="Editar nombre, tipo y detalle/Alias/CBU de una caja o cuenta existente",
)
def update_cash_account(
    account_id: UUID,
    payload: UpdateCashAccountDto,
    _current_user: CurrentUserDep,
    service: CashServiceDep,
) -> CashAccountResponseDto:
    return service.update_account(account_id, payload)


@router.patch(
    "/cash-accounts/{account_id}/status",
    response_model=CashAccountResponseDto,
    summary="Activar o archivar/desactivar una caja o cuenta financiera",
)
def set_cash_account_status(
    account_id: UUID,
    payload: ToggleCashAccountStatusDto,
    _current_user: CurrentUserDep,
    service: CashServiceDep,
) -> CashAccountResponseDto:
    return service.set_account_status(account_id, payload)


@router.delete(
    "/cash-accounts/{account_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar físicamente una cuenta que aún no registra movimientos históricos",
)
def delete_cash_account(
    account_id: UUID,
    _current_user: CurrentUserDep,
    service: CashServiceDep,
) -> Response:
    service.delete_account(account_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/expense-categories",
    response_model=list[ExpenseCategoryResponseDto],
    summary="Listar todas las categorías de gastos registradas",
)
def list_expense_categories(
    _current_user: CurrentUserDep,
    service: CashServiceDep,
) -> list[ExpenseCategoryResponseDto]:
    return service.list_expense_categories()


@router.post(
    "/expense-categories",
    response_model=ExpenseCategoryResponseDto,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar una nueva categoría de gastos",
)
def create_expense_category(
    payload: CreateExpenseCategoryDto,
    _current_user: CurrentUserDep,
    service: CashServiceDep,
) -> ExpenseCategoryResponseDto:
    return service.create_expense_category(payload)


@router.delete(
    "/expense-categories/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar una categoría de gastos personalizada",
)
def delete_expense_category(
    category_id: UUID,
    _current_user: CurrentUserDep,
    service: CashServiceDep,
) -> Response:
    service.delete_expense_category(category_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/cash-movements/incomes",
    response_model=CashMovementResponseDto,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar un ingreso manual o carga de saldo inicial en una cuenta",
)
def register_income(
    payload: RegisterIncomeDto,
    current_user: CurrentUserDep,
    service: CashServiceDep,
) -> CashMovementResponseDto:
    return service.register_income(payload, actor_id=current_user.id)


@router.post(
    "/cash-movements/expenses",
    response_model=CashMovementResponseDto,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar un gasto operativo descontando saldo de la cuenta elegida",
)
def register_expense(
    payload: RegisterExpenseDto,
    current_user: CurrentUserDep,
    service: CashServiceDep,
) -> CashMovementResponseDto:
    return service.register_expense(payload, actor_id=current_user.id)


@router.post(
    "/cash-movements/transfers",
    response_model=list[CashMovementResponseDto],
    status_code=status.HTTP_201_CREATED,
    summary="Transferir dinero de forma atómica entre dos cuentas propias",
)
def transfer_between_accounts(
    payload: TransferBetweenAccountsDto,
    current_user: CurrentUserDep,
    service: CashServiceDep,
) -> list[CashMovementResponseDto]:
    return service.transfer_between_accounts(payload, actor_id=current_user.id)


@router.get(
    "/cash-movements",
    response_model=list[CashMovementResponseDto],
    summary="Listar el libro diario de movimientos monetarios con filtros opcionales",
)
def list_cash_movements(
    _current_user: CurrentUserDep,
    service: CashServiceDep,
    cash_account_id: Annotated[UUID | None, Query()] = None,
    expense_category_id: Annotated[UUID | None, Query()] = None,
    expenses_only: Annotated[bool, Query()] = False,
) -> list[CashMovementResponseDto]:
    return service.list_movements(
        cash_account_id=cash_account_id,
        expense_category_id=expense_category_id,
        expenses_only=expenses_only,
    )


@router.delete(
    "/cash-movements/{movement_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar un gasto registrado y reintegrar el importe a la cuenta de origen (#62)",
)
def delete_expense_movement(
    movement_id: UUID,
    _current_user: CurrentUserDep,
    service: CashServiceDep,
) -> Response:
    service.delete_expense_movement(movement_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
