"""Implementación SQLAlchemy 2.0 del repositorio de Perfil Fiscal opcional (#23, #24)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.entities.fiscal import FiscalProfile
from app.infrastructure.db.models.fiscal_models import FiscalProfileModel


class SqlAlchemyFiscalProfileRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_singleton(self) -> FiscalProfile | None:
        stmt = select(FiscalProfileModel).limit(1)
        model = self._session.scalar(stmt)
        return model.to_entity() if model is not None else None

    def save(self, profile: FiscalProfile) -> FiscalProfile:
        existing = self._session.get(FiscalProfileModel, profile.id)
        if existing is None:
            existing = self._session.scalar(select(FiscalProfileModel).limit(1))
        if existing is None:
            model = FiscalProfileModel.from_entity(profile)
            self._session.add(model)
        else:
            existing.is_fiscal_enabled = profile.is_fiscal_enabled
            existing.business_name = profile.business_name
            existing.cuit = profile.cuit
            existing.tax_condition = profile.tax_condition.value
            existing.point_of_sale = profile.point_of_sale
            existing.gross_income_number = profile.gross_income_number
            existing.fiscal_address = profile.fiscal_address
            existing.activity_start_date = profile.activity_start_date
            existing.arca_environment = profile.arca_environment.value
            existing.certificate_pem = profile.certificate_pem
            existing.private_key_pem = profile.private_key_pem
            existing.wsaa_token = profile.wsaa_token
            existing.wsaa_sign = profile.wsaa_sign
            existing.wsaa_expires_at = profile.wsaa_expires_at
            existing.updated_at = profile.updated_at
            model = existing

        self._session.commit()
        self._session.refresh(model)
        return model.to_entity()
