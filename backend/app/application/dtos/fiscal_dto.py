"""DTOs para consultar y actualizar la Configuración Fiscal opcional del negocio (#23)."""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.entities.fiscal import FiscalProfile
from app.domain.enums import TaxCondition


class UpdateFiscalProfileDto(BaseModel):
    is_fiscal_enabled: bool = False
    business_name: str | None = Field(default=None, max_length=160)
    cuit: str | None = Field(default=None, max_length=20)
    tax_condition: TaxCondition = TaxCondition.MONOTRIBUTO
    point_of_sale: int = Field(default=1, ge=1, le=99999)
    gross_income_number: str | None = Field(default=None, max_length=60)
    fiscal_address: str | None = Field(default=None, max_length=220)
    activity_start_date: date | None = None


class FiscalProfileResponseDto(BaseModel):
    id: UUID
    is_fiscal_enabled: bool
    business_name: str | None
    cuit: str | None
    tax_condition: TaxCondition
    point_of_sale: int
    gross_income_number: str | None
    fiscal_address: str | None
    activity_start_date: date | None
    updated_at: datetime

    @classmethod
    def from_entity(cls, profile: FiscalProfile) -> "FiscalProfileResponseDto":
        return cls(
            id=profile.id,
            is_fiscal_enabled=profile.is_fiscal_enabled,
            business_name=profile.business_name,
            cuit=profile.cuit,
            tax_condition=profile.tax_condition,
            point_of_sale=profile.point_of_sale,
            gross_income_number=profile.gross_income_number,
            fiscal_address=profile.fiscal_address,
            activity_start_date=profile.activity_start_date,
            updated_at=profile.updated_at,
        )
