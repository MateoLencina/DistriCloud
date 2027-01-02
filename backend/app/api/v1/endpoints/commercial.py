"""Endpoints REST para Listas de Precios, Mostrador Rápido POS y Agenda Operativa (#60)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CommercialServiceDep, CurrentUserDep
from app.application.dtos.commercial_dto import (
    AgendaItemResponseDto,
    AgendaOverviewDto,
    CreateAgendaItemDto,
    CreatePriceListDto,
    PosCheckoutRequestDto,
    PosCheckoutResponseDto,
    PriceListResponseDto,
    ToggleAgendaCompletedDto,
    UpdateAgendaItemDto,
    UpdatePriceListDto,
)
from app.domain.enums import AgendaItemKind, AgendaUrgencyStatus

router = APIRouter(tags=["Mostrador POS, Listas de Precios y Agenda"])


# ─────────────────────────────────────────────────────────────────
# LISTAS DE PRECIOS (/api/v1/price-lists)
# ─────────────────────────────────────────────────────────────────
@router.get(
    "/price-lists",
    response_model=list[PriceListResponseDto],
    summary="Listar todas las listas de precios configuradas",
)
def list_price_lists(
    _current_user: CurrentUserDep,
    service: CommercialServiceDep,
    only_active: Annotated[bool, Query()] = False,
) -> list[PriceListResponseDto]:
    return service.list_price_lists(only_active=only_active)


@router.post(
    "/price-lists",
    response_model=PriceListResponseDto,
    status_code=status.HTTP_201_CREATED,
    summary="Crear una nueva lista de precios con ajuste porcentual",
)
def create_price_list(
    payload: CreatePriceListDto,
    _current_user: CurrentUserDep,
    service: CommercialServiceDep,
) -> PriceListResponseDto:
    return service.create_price_list(payload)


@router.put(
    "/price-lists/{price_list_id}",
    response_model=PriceListResponseDto,
    summary="Actualizar una lista de precios existente",
)
def update_price_list(
    price_list_id: UUID,
    payload: UpdatePriceListDto,
    _current_user: CurrentUserDep,
    service: CommercialServiceDep,
) -> PriceListResponseDto:
    return service.update_price_list(price_list_id, payload)


@router.delete(
    "/price-lists/{price_list_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar una lista de precios desvinculando clientes asociados",
)
def delete_price_list(
    price_list_id: UUID,
    _current_user: CurrentUserDep,
    service: CommercialServiceDep,
) -> Response:
    service.delete_price_list(price_list_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ─────────────────────────────────────────────────────────────────
# MOSTRADOR RÁPIDO / POS EN 1 CLIC (/api/v1/pos/checkout)
# ─────────────────────────────────────────────────────────────────
@router.post(
    "/pos/checkout",
    response_model=PosCheckoutResponseDto,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar venta en Mostrador POS (Pedido + Entrega -Stock + Cobro +Caja en 1 paso)",
)
def pos_checkout(
    payload: PosCheckoutRequestDto,
    current_user: CurrentUserDep,
    service: CommercialServiceDep,
) -> PosCheckoutResponseDto:
    return service.pos_checkout(payload, actor_id=current_user.id)


# ─────────────────────────────────────────────────────────────────
# AGENDA OPERATIVA Y VENCIMIENTOS (/api/v1/agenda)
# ─────────────────────────────────────────────────────────────────
@router.get(
    "/agenda",
    response_model=AgendaOverviewDto,
    summary="Listar recordatorios, cheques y vencimientos con semáforo de urgencia",
)
def list_agenda(
    _current_user: CurrentUserDep,
    service: CommercialServiceDep,
    urgency: Annotated[AgendaUrgencyStatus | None, Query()] = None,
    kind: Annotated[AgendaItemKind | None, Query()] = None,
    include_completed: Annotated[bool, Query()] = True,
) -> AgendaOverviewDto:
    return service.list_agenda_overview(
        urgency=urgency,
        kind=kind,
        include_completed=include_completed,
    )


@router.post(
    "/agenda",
    response_model=AgendaItemResponseDto,
    status_code=status.HTTP_201_CREATED,
    summary="Agendar un nuevo vencimiento, cheque, cobranza o tarea operativa",
)
def create_agenda_item(
    payload: CreateAgendaItemDto,
    current_user: CurrentUserDep,
    service: CommercialServiceDep,
) -> AgendaItemResponseDto:
    return service.create_agenda_item(payload, actor_id=current_user.id)


@router.put(
    "/agenda/{item_id}",
    response_model=AgendaItemResponseDto,
    summary="Editar un vencimiento o tarea de la agenda",
)
def update_agenda_item(
    item_id: UUID,
    payload: UpdateAgendaItemDto,
    _current_user: CurrentUserDep,
    service: CommercialServiceDep,
) -> AgendaItemResponseDto:
    return service.update_agenda_item(item_id, payload)


@router.patch(
    "/agenda/{item_id}/completion",
    response_model=AgendaItemResponseDto,
    summary="Marcar un vencimiento/tarea como completado o reabrirlo",
)
def toggle_agenda_completed(
    item_id: UUID,
    payload: ToggleAgendaCompletedDto,
    _current_user: CurrentUserDep,
    service: CommercialServiceDep,
) -> AgendaItemResponseDto:
    return service.set_agenda_item_completed(item_id, payload.is_completed)


@router.delete(
    "/agenda/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar un ítem de la agenda operativa",
)
def delete_agenda_item(
    item_id: UUID,
    _current_user: CurrentUserDep,
    service: CommercialServiceDep,
) -> Response:
    service.delete_agenda_item(item_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
