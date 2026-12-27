"""Servicio de Aplicación para la Configuración Fiscal opcional del negocio (#23)."""

from app.application.dtos.fiscal_dto import FiscalProfileResponseDto, UpdateFiscalProfileDto
from app.application.interfaces.fiscal_repository import FiscalProfileRepository
from app.domain.entities.fiscal import FiscalProfile


class FiscalService:
    """Gestiona el perfil fiscal opcional (ARCA) sin bloquear negocios que no lo usen."""

    def __init__(self, repo: FiscalProfileRepository) -> None:
        self._repo = repo

    def get_profile(self) -> FiscalProfileResponseDto:
        profile = self._repo.get_singleton()
        if profile is None:
            profile = self._repo.save(FiscalProfile(is_fiscal_enabled=False))
        return FiscalProfileResponseDto.from_entity(profile)

    def update_profile(self, dto: UpdateFiscalProfileDto) -> FiscalProfileResponseDto:
        profile = self._repo.get_singleton()
        if profile is None:
            profile = FiscalProfile()
        profile.update(
            is_fiscal_enabled=dto.is_fiscal_enabled,
            business_name=dto.business_name,
            cuit=dto.cuit,
            tax_condition=dto.tax_condition,
            point_of_sale=dto.point_of_sale,
            gross_income_number=dto.gross_income_number,
            fiscal_address=dto.fiscal_address,
            activity_start_date=dto.activity_start_date,
        )
        saved = self._repo.save(profile)
        return FiscalProfileResponseDto.from_entity(saved)
