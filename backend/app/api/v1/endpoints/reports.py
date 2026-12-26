"""Endpoints REST protegidos para Informes Gerenciales y Tablero Ejecutivo (HU-07)."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUserDep, ReportsServiceDep
from app.application.dtos.reports_dto import ManagementReportDto

router = APIRouter(prefix="/reports", tags=["Reports & KPIs"])


@router.get(
    "/management",
    response_model=ManagementReportDto,
    summary="Obtener los 5 informes gerenciales consolidados (filtrable por fechas)",
)
def get_management_report(
    _current_user: CurrentUserDep,
    service: ReportsServiceDep,
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
) -> ManagementReportDto:
    return service.get_management_report(start_date=start_date, end_date=end_date)
