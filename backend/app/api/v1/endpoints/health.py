"""Endpoints de salud, resumen modular y Tablero Ejecutivo en vivo (#48)."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import CurrentUserDep, DashboardServiceDep
from app.application.dtos.system_dto import ExecutiveDashboardDto, SystemOverviewDto
from app.application.services.system_service import SystemStatusService
from app.core.config import Settings, get_settings

router = APIRouter(tags=["System"])

SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_system_service(settings: SettingsDep) -> SystemStatusService:
    return SystemStatusService(
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
    )


SystemServiceDep = Annotated[SystemStatusService, Depends(get_system_service)]


@router.get("/health", summary="Verificar disponibilidad de la API")
def health_check(settings: SettingsDep) -> dict[str, str]:
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
    }


@router.get(
    "/system/overview",
    response_model=SystemOverviewDto,
    summary="Obtener estado general y módulos diferenciados de DistriCloud",
)
def system_overview(service: SystemServiceDep) -> SystemOverviewDto:
    return service.get_overview()


@router.get(
    "/system/dashboard",
    response_model=ExecutiveDashboardDto,
    summary="Obtener métricas operativas y financieras en tiempo real del Tablero Ejecutivo (#48)",
)
def executive_dashboard(
    _current_user: CurrentUserDep,
    service: DashboardServiceDep,
) -> ExecutiveDashboardDto:
    return service.get_executive_dashboard()
