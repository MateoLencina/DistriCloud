"""Modelo ORM SQLAlchemy 2.0 para la tabla fiscal_profiles (#23)."""

from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, Date, DateTime, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.entities.fiscal import FiscalProfile
from app.domain.enums import TaxCondition
from app.infrastructure.db.base import Base


def _ensure_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


class FiscalProfileModel(Base):
    """Configuración fiscal opcional del negocio emisor."""

    __tablename__ = "fiscal_profiles"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    is_fiscal_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    business_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    cuit: Mapped[str | None] = mapped_column(String(20), nullable=True)
    tax_condition: Mapped[str] = mapped_column(
        String(32), nullable=False, default=TaxCondition.MONOTRIBUTO.value
    )
    point_of_sale: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    gross_income_number: Mapped[str | None] = mapped_column(String(60), nullable=True)
    fiscal_address: Mapped[str | None] = mapped_column(String(220), nullable=True)
    activity_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    def to_entity(self) -> FiscalProfile:
        return FiscalProfile(
            id=self.id,
            is_fiscal_enabled=self.is_fiscal_enabled,
            business_name=self.business_name,
            cuit=self.cuit,
            tax_condition=TaxCondition(self.tax_condition),
            point_of_sale=self.point_of_sale,
            gross_income_number=self.gross_income_number,
            fiscal_address=self.fiscal_address,
            activity_start_date=self.activity_start_date,
            updated_at=_ensure_utc(self.updated_at),
        )

    @classmethod
    def from_entity(cls, entity: FiscalProfile) -> "FiscalProfileModel":
        return cls(
            id=entity.id,
            is_fiscal_enabled=entity.is_fiscal_enabled,
            business_name=entity.business_name,
            cuit=entity.cuit,
            tax_condition=entity.tax_condition.value,
            point_of_sale=entity.point_of_sale,
            gross_income_number=entity.gross_income_number,
            fiscal_address=entity.fiscal_address,
            activity_start_date=entity.activity_start_date,
            updated_at=entity.updated_at,
        )
