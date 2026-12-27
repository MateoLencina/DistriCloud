"""Endpoints REST protegidos para la Configuración Fiscal Argentina Opcional (#23)."""

from fastapi import APIRouter

from app.api.deps import CurrentUserDep, FiscalServiceDep
from app.application.dtos.fiscal_dto import FiscalProfileResponseDto, UpdateFiscalProfileDto

router = APIRouter(tags=["Argentine Fiscal Profile (Optional)"])


@router.get(
    "/fiscal-profile",
    response_model=FiscalProfileResponseDto,
    summary="Consultar el perfil fiscal opcional del negocio (desactivado por defecto)",
)
def get_fiscal_profile(
    _current_user: CurrentUserDep,
    service: FiscalServiceDep,
) -> FiscalProfileResponseDto:
    return service.get_profile()


@router.put(
    "/fiscal-profile",
    response_model=FiscalProfileResponseDto,
    summary="Activar, editar o desactivar los datos fiscales del negocio emisor (ARCA)",
)
def update_fiscal_profile(
    payload: UpdateFiscalProfileDto,
    _current_user: CurrentUserDep,
    service: FiscalServiceDep,
) -> FiscalProfileResponseDto:
    return service.update_profile(payload)
