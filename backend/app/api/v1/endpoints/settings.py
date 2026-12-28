"""Endpoints REST protegidos para Ajustes del Sistema, Respaldo (.zip) y Auditoría (#38)."""

from fastapi import APIRouter, Response

from app.api.deps import CurrentUserDep, SettingsServiceDep
from app.application.dtos.settings_dto import (
    AuditEventDto,
    InvoiceDesignDto,
    SystemSettingsResponseDto,
    UpdateSystemSettingsDto,
)

router = APIRouter(prefix="/settings", tags=["System Settings & Backup"])


@router.get(
    "",
    response_model=SystemSettingsResponseDto,
    summary="Obtener la configuración general y reglas comerciales del negocio",
)
def get_system_settings(
    _current_user: CurrentUserDep,
    service: SettingsServiceDep,
) -> SystemSettingsResponseDto:
    return service.get_settings()


@router.put(
    "",
    response_model=SystemSettingsResponseDto,
    summary="Guardar la configuración general y reglas comerciales del negocio",
)
def update_system_settings(
    payload: UpdateSystemSettingsDto,
    _current_user: CurrentUserDep,
    service: SettingsServiceDep,
) -> SystemSettingsResponseDto:
    return service.update_settings(payload)


@router.put(
    "/invoice-design",
    response_model=SystemSettingsResponseDto,
    summary="Guardar el diseño personalizado de facturas y comprobantes (#40)",
)
def update_invoice_design(
    payload: InvoiceDesignDto,
    _current_user: CurrentUserDep,
    service: SettingsServiceDep,
) -> SystemSettingsResponseDto:
    return service.update_invoice_design(payload)


@router.get(
    "/audit-events",
    response_model=list[AuditEventDto],
    summary="Listar los últimos eventos relevantes de operación del sistema",
)
def list_audit_events(
    _current_user: CurrentUserDep,
    service: SettingsServiceDep,
) -> list[AuditEventDto]:
    return service.list_audit_events()


@router.get(
    "/backup",
    summary="Descargar respaldo integral (.zip con planillas Excel de todo el negocio)",
)
def download_full_backup(
    _current_user: CurrentUserDep,
    service: SettingsServiceDep,
) -> Response:
    zip_bytes, filename = service.export_full_backup_zip()
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
