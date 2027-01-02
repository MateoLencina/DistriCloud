"""Endpoints REST para Directorio 360°, Cuentas Corrientes FIFO y Notas de Crédito (#50)."""

from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Response, status

from app.api.deps import AccountServiceDep, CurrentUserDep
from app.application.dtos.account_dto import (
    AccountsDirectoryOverviewDto,
    AccountStatementDto,
    CreateCreditNoteDto,
    CreditNoteResponseDto,
    FifoAccountPaymentDto,
    FifoPaymentResultDto,
    ImportContactsFileDto,
    ImportContactsResultDto,
)
from app.domain.enums import OrderType

router = APIRouter(prefix="/accounts", tags=["Contactos y Cuentas Corrientes"])


@router.get(
    "/contacts",
    response_model=AccountsDirectoryOverviewDto,
    summary="Directorio unificado 360° de Clientes y Proveedores con saldos reales",
)
def list_contacts_directory(
    _current_user: CurrentUserDep,
    service: AccountServiceDep,
    party_type: Literal["ALL", "CUSTOMER", "SUPPLIER"] = "ALL",
    only_with_balance: bool = False,
    search: str | None = None,
) -> AccountsDirectoryOverviewDto:
    return service.list_contacts_directory(
        party_type=party_type,
        only_with_balance=only_with_balance,
        search=search,
    )


@router.get(
    "/contacts/export",
    summary="Exportar contactos (Clientes y/o Proveedores) a Excel (.xlsx) o CSV (.csv) (#62)",
)
def export_contacts_directory(
    _current_user: CurrentUserDep,
    service: AccountServiceDep,
    format: Literal["xlsx", "csv"] = "xlsx",
    party_type: Literal["ALL", "CUSTOMER", "SUPPLIER"] = "ALL",
) -> Response:
    content, media_type, filename = service.export_contacts_directory(
        export_format=format,
        party_type=party_type,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/contacts/import",
    response_model=ImportContactsResultDto,
    summary="Importar contactos distinguiendo Clientes y Proveedores desde Excel o CSV (#62)",
)
def import_contacts_directory(
    payload: ImportContactsFileDto,
    _current_user: CurrentUserDep,
    service: AccountServiceDep,
) -> ImportContactsResultDto:
    return service.import_contacts_directory(payload)


@router.get(
    "/customers/{customer_id}/statement",
    response_model=AccountStatementDto,
    summary="Extracto cronológico e imprimible de Cuenta Corriente de un Cliente",
)
def get_customer_statement(
    customer_id: UUID,
    _current_user: CurrentUserDep,
    service: AccountServiceDep,
    start_date: date | None = None,
    end_date: date | None = None,
) -> AccountStatementDto:
    return service.get_customer_statement(
        customer_id,
        start_date=start_date,
        end_date=end_date,
    )


@router.get(
    "/suppliers/{supplier_id}/statement",
    response_model=AccountStatementDto,
    summary="Extracto cronológico e imprimible de Cuenta Corriente de un Proveedor",
)
def get_supplier_statement(
    supplier_id: UUID,
    _current_user: CurrentUserDep,
    service: AccountServiceDep,
    start_date: date | None = None,
    end_date: date | None = None,
) -> AccountStatementDto:
    return service.get_supplier_statement(
        supplier_id,
        start_date=start_date,
        end_date=end_date,
    )


@router.post(
    "/customers/{customer_id}/fifo-payment",
    response_model=FifoPaymentResultDto,
    summary="Registrar cobro global a cuenta de Cliente con imputación automática FIFO",
)
def register_customer_fifo_payment(
    customer_id: UUID,
    payload: FifoAccountPaymentDto,
    current_user: CurrentUserDep,
    service: AccountServiceDep,
) -> FifoPaymentResultDto:
    return service.apply_customer_fifo_payment(
        customer_id,
        payload,
        actor_id=current_user.id,
    )


@router.post(
    "/suppliers/{supplier_id}/fifo-payment",
    response_model=FifoPaymentResultDto,
    summary="Registrar pago global a cuenta a Proveedor con imputación automática FIFO",
)
def register_supplier_fifo_payment(
    supplier_id: UUID,
    payload: FifoAccountPaymentDto,
    current_user: CurrentUserDep,
    service: AccountServiceDep,
) -> FifoPaymentResultDto:
    return service.apply_supplier_fifo_payment(
        supplier_id,
        payload,
        actor_id=current_user.id,
    )


@router.get(
    "/credit-notes",
    response_model=list[CreditNoteResponseDto],
    summary="Listar Devoluciones y Notas de Crédito emitidas (Ventas y Compras)",
)
def list_credit_notes(
    _current_user: CurrentUserDep,
    service: AccountServiceDep,
    order_type: OrderType | None = None,
    customer_id: UUID | None = None,
    supplier_id: UUID | None = None,
) -> list[CreditNoteResponseDto]:
    return service.list_credit_notes(
        order_type=order_type,
        customer_id=customer_id,
        supplier_id=supplier_id,
    )


@router.post(
    "/credit-notes",
    response_model=CreditNoteResponseDto,
    status_code=status.HTTP_201_CREATED,
    summary="Emitir Nota de Crédito / Devolución con ajuste de stock y saldo en Cta. Cte.",
)
def create_credit_note(
    payload: CreateCreditNoteDto,
    current_user: CurrentUserDep,
    service: AccountServiceDep,
) -> CreditNoteResponseDto:
    return service.create_credit_note(payload, actor_id=current_user.id)
