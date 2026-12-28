"""Endpoints REST protegidos para Configuración Fiscal y conexión electrónica ARCA (#23, #24)."""

from fastapi import APIRouter

from app.api.deps import CurrentUserDep, FiscalServiceDep
from app.application.dtos.fiscal_dto import (
    ArcaConnectionTestResultDto,
    FiscalProfileResponseDto,
    GenerateCsrRequestDto,
    GenerateCsrResponseDto,
    UpdateFiscalProfileDto,
)

router = APIRouter(tags=["Argentine Fiscal Profile & ARCA (Optional)"])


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
    summary="Activar, editar o desactivar los datos fiscales y certificados ARCA",
)
def update_fiscal_profile(
    payload: UpdateFiscalProfileDto,
    _current_user: CurrentUserDep,
    service: FiscalServiceDep,
) -> FiscalProfileResponseDto:
    return service.update_profile(payload)


@router.post(
    "/fiscal-profile/generate-csr",
    response_model=GenerateCsrResponseDto,
    summary="Generar Clave Privada RSA 2048 + Pedido CSR para tramitar certificado en ARCA",
)
def generate_arca_csr(
    payload: GenerateCsrRequestDto,
    _current_user: CurrentUserDep,
    service: FiscalServiceDep,
) -> GenerateCsrResponseDto:
    return service.generate_csr(payload)


@router.post(
    "/fiscal-profile/test-connection",
    response_model=ArcaConnectionTestResultDto,
    summary="Probar autenticación WSAA con ARCA (o validar modo Simulación)",
)
def test_arca_connection(
    _current_user: CurrentUserDep,
    service: FiscalServiceDep,
) -> ArcaConnectionTestResultDto:
    return service.test_arca_connection()
