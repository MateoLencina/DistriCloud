"""DTOs de la capa de Aplicación para estado y navegación modular del sistema."""

from pydantic import BaseModel


class ModuleSummaryDto(BaseModel):
    """Resumen navegable de un módulo funcional del ERP."""

    key: str
    name: str
    description: str
    route: str
    status: str


class SystemOverviewDto(BaseModel):
    """Vista general del estado del backend y sus módulos de negocio."""

    app_name: str
    version: str
    environment: str
    cloud_ready: bool
    modules: list[ModuleSummaryDto]
