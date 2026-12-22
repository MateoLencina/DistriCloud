"""Endpoints de salud y resumen modular del sistema."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.application.dtos.system_dto import SystemOverviewDto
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
