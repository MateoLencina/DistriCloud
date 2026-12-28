"""DTOs de entrada y salida para Ajustes del Sistema, Respaldos y Auditoría (#38)."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.entities.settings import SystemSettings
from app.domain.enums import OrderDeliveryStatus


class UpdateSystemSettingsDto(BaseModel):
    company_name: str = Field(default="DistriCloud", min_length=2, max_length=120)
    company_phone: str | None = Field(default=None, max_length=60)
    company_address: str | None = Field(default=None, max_length=200)
    company_email: str | None = Field(default=None, max_length=255)
    default_margin_percent: Decimal = Field(default=Decimal("30.00"), ge=Decimal("0"))
    price_rounding_step: int = Field(default=1)
    allow_negative_stock_delivery: bool = True
    default_min_stock_alert: int = Field(default=0, ge=0)
    default_order_initial_status: OrderDeliveryStatus = OrderDeliveryStatus.DRAFT
    sale_order_prefix: str = Field(default="S", min_length=1, max_length=10)
    purchase_order_prefix: str = Field(default="P", min_length=1, max_length=10)
    hide_cancelled_orders_by_default: bool = True
    default_cash_account_id: UUID | None = None


class SystemSettingsResponseDto(BaseModel):
    id: UUID
    company_name: str
    company_phone: str | None
    company_address: str | None
    company_email: str | None
    default_margin_percent: Decimal
    price_rounding_step: int
    allow_negative_stock_delivery: bool
    default_min_stock_alert: int
    default_order_initial_status: OrderDeliveryStatus
    sale_order_prefix: str
    purchase_order_prefix: str
    hide_cancelled_orders_by_default: bool
    default_cash_account_id: UUID | None
    updated_at: datetime

    @classmethod
    def from_entity(cls, entity: SystemSettings) -> "SystemSettingsResponseDto":
        return cls(
            id=entity.id,
            company_name=entity.company_name,
            company_phone=entity.company_phone,
            company_address=entity.company_address,
            company_email=entity.company_email,
            default_margin_percent=entity.default_margin_percent,
            price_rounding_step=entity.price_rounding_step,
            allow_negative_stock_delivery=entity.allow_negative_stock_delivery,
            default_min_stock_alert=entity.default_min_stock_alert,
            default_order_initial_status=entity.default_order_initial_status,
            sale_order_prefix=entity.sale_order_prefix,
            purchase_order_prefix=entity.purchase_order_prefix,
            hide_cancelled_orders_by_default=entity.hide_cancelled_orders_by_default,
            default_cash_account_id=entity.default_cash_account_id,
            updated_at=entity.updated_at,
        )


class AuditEventDto(BaseModel):
    occurred_at: datetime
    category: Literal["SALE", "PURCHASE", "CASH", "STOCK"]
    title: str
    detail: str
    actor_name: str
