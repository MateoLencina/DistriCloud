"""Endpoints REST para Logística: Picking Consolidado, Hoja de Ruta e Inventario Físico (#58)."""

from fastapi import APIRouter

from app.api.deps import CurrentUserDep, LogisticsServiceDep
from app.application.dtos.logistics_dto import (
    ApplyPhysicalInventoryRequestDto,
    ApplyPhysicalInventoryResponseDto,
    BuildLogisticsSheetRequestDto,
    PickingSheetResponseDto,
    RouteSheetResponseDto,
)

router = APIRouter(prefix="/logistics", tags=["Logística y Depósito"])


@router.post(
    "/picking-sheet",
    response_model=PickingSheetResponseDto,
    summary="Generar planilla consolidada de Picking para pedidos de venta",
)
def build_picking_sheet(
    payload: BuildLogisticsSheetRequestDto,
    _current_user: CurrentUserDep,
    service: LogisticsServiceDep,
) -> PickingSheetResponseDto:
    return service.build_picking_sheet(payload)


@router.post(
    "/route-sheet",
    response_model=RouteSheetResponseDto,
    summary="Generar Hoja de Ruta de Reparto agrupada por ciudad y saldos a cobrar",
)
def build_route_sheet(
    payload: BuildLogisticsSheetRequestDto,
    _current_user: CurrentUserDep,
    service: LogisticsServiceDep,
) -> RouteSheetResponseDto:
    return service.build_route_sheet(payload)


@router.post(
    "/physical-inventory",
    response_model=ApplyPhysicalInventoryResponseDto,
    summary="Aplicar recuento físico masivo de stock con trazabilidad en Kardex",
)
def apply_physical_inventory(
    payload: ApplyPhysicalInventoryRequestDto,
    current_user: CurrentUserDep,
    service: LogisticsServiceDep,
) -> ApplyPhysicalInventoryResponseDto:
    return service.apply_physical_inventory(payload, actor_id=current_user.id)
