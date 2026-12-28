"""Modelo ORM SQLAlchemy 2.0 para system_settings (#38, #40)."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, Numeric, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.entities.settings import InvoiceDesignSettings, SystemSettings
from app.domain.enums import OrderDeliveryStatus
from app.infrastructure.db.base import Base


def _ensure_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


class SystemSettingsModel(Base):
    """Tabla system_settings (registro único de configuración general del negocio)."""

    __tablename__ = "system_settings"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    company_name: Mapped[str] = mapped_column(
        String(120), nullable=False, default="DistriCloud"
    )
    company_phone: Mapped[str | None] = mapped_column(String(60), nullable=True)
    company_address: Mapped[str | None] = mapped_column(String(200), nullable=True)
    company_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    default_margin_percent: Mapped[Decimal] = mapped_column(
        Numeric(8, 2), nullable=False, default=Decimal("30.00")
    )
    price_rounding_step: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    allow_negative_stock_delivery: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    default_min_stock_alert: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    default_order_initial_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=OrderDeliveryStatus.DRAFT.value
    )
    sale_order_prefix: Mapped[str] = mapped_column(String(10), nullable=False, default="S")
    purchase_order_prefix: Mapped[str] = mapped_column(String(10), nullable=False, default="P")
    hide_cancelled_orders_by_default: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    show_order_margin_preview: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    default_cash_account_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cash_accounts.id", ondelete="SET NULL"),
        nullable=True,
    )
    invoice_design: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

    def to_entity(self) -> SystemSettings:
        return SystemSettings(
            id=self.id,
            company_name=self.company_name,
            company_phone=self.company_phone,
            company_address=self.company_address,
            company_email=self.company_email,
            default_margin_percent=Decimal(self.default_margin_percent),
            price_rounding_step=self.price_rounding_step,
            allow_negative_stock_delivery=self.allow_negative_stock_delivery,
            default_min_stock_alert=self.default_min_stock_alert,
            default_order_initial_status=OrderDeliveryStatus(self.default_order_initial_status),
            sale_order_prefix=self.sale_order_prefix,
            purchase_order_prefix=self.purchase_order_prefix,
            hide_cancelled_orders_by_default=self.hide_cancelled_orders_by_default,
            show_order_margin_preview=self.show_order_margin_preview,
            default_cash_account_id=self.default_cash_account_id,
            invoice_design=InvoiceDesignSettings.from_dict(self.invoice_design),
            updated_at=_ensure_utc(self.updated_at),
        )
