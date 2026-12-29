"""Endpoints REST protegidos para el módulo de Promociones y Ofertas (#44)."""

from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUserDep, PromotionServiceDep
from app.application.dtos.promotion_dto import (
    PromotionResponseDto,
    SavePromotionDto,
    SetPromotionStatusDto,
)

router = APIRouter(prefix="/promotions", tags=["Promotions & Offers"])


@router.get(
    "",
    response_model=list[PromotionResponseDto],
    summary="Listar promociones y ofertas (opcionalmente solo las vigentes hoy)",
)
def list_promotions(
    _current_user: CurrentUserDep,
    service: PromotionServiceDep,
    only_active: bool = Query(default=False),
) -> list[PromotionResponseDto]:
    return service.list_promotions(only_active=only_active)


@router.post(
    "",
    response_model=PromotionResponseDto,
    status_code=status.HTTP_201_CREATED,
    summary="Crear una nueva promoción u oferta comercial",
)
def create_promotion(
    payload: SavePromotionDto,
    _current_user: CurrentUserDep,
    service: PromotionServiceDep,
) -> PromotionResponseDto:
    return service.create_promotion(payload)


@router.put(
    "/{promotion_id}",
    response_model=PromotionResponseDto,
    summary="Editar una promoción u oferta existente",
)
def update_promotion(
    promotion_id: UUID,
    payload: SavePromotionDto,
    _current_user: CurrentUserDep,
    service: PromotionServiceDep,
) -> PromotionResponseDto:
    return service.update_promotion(promotion_id, payload)


@router.patch(
    "/{promotion_id}/status",
    response_model=PromotionResponseDto,
    summary="Activar o pausar manualmente una promoción",
)
def set_promotion_status(
    promotion_id: UUID,
    payload: SetPromotionStatusDto,
    _current_user: CurrentUserDep,
    service: PromotionServiceDep,
) -> PromotionResponseDto:
    return service.set_promotion_status(promotion_id, payload.is_active)


@router.delete(
    "/{promotion_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar una promoción u oferta",
)
def delete_promotion(
    promotion_id: UUID,
    _current_user: CurrentUserDep,
    service: PromotionServiceDep,
) -> None:
    service.delete_promotion(promotion_id)
