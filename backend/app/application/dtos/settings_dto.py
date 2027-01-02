"""DTOs de entrada y salida para Ajustes, Diseñador de Comprobantes y Backup (#38, #40)."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.entities.settings import (
    DEFAULT_FOOTER_LEGEND,
    InvoiceColumnsConfig,
    InvoiceDesignSettings,
    SystemSettings,
)
from app.domain.enums import OrderDeliveryStatus

InvoiceTemplatePresetLiteral = Literal[
    "MINIMAL_PAPER",
    "CLASSIC_ODOO",
    "COMPACT_WHOLESALE",
    "MODERN_BRAND",
    "THERMAL_80MM",
]
LogoSizeLiteral = Literal["SMALL", "MEDIUM", "LARGE"]
HeaderAlignmentLiteral = Literal["LEFT", "CENTER", "RIGHT"]
FontScaleLiteral = Literal["COMPACT", "NORMAL", "LARGE"]
TableBorderLiteral = Literal["FULL_GRID", "HORIZONTAL", "MINIMAL"]
PaperFormatLiteral = Literal["A4", "A5", "THERMAL_80MM"]


class InvoiceColumnsConfigDto(BaseModel):
    show_code: bool = True
    show_quantity: bool = True
    show_description: bool = True
    show_unit_price: bool = True
    show_discount: bool = True
    show_vat: bool = False
    show_subtotal: bool = True

    def to_entity(self) -> InvoiceColumnsConfig:
        return InvoiceColumnsConfig(
            show_code=self.show_code,
            show_quantity=self.show_quantity,
            show_description=self.show_description,
            show_unit_price=self.show_unit_price,
            show_discount=self.show_discount,
            show_vat=self.show_vat,
            show_subtotal=self.show_subtotal,
        )

    @classmethod
    def from_entity(cls, entity: InvoiceColumnsConfig) -> "InvoiceColumnsConfigDto":
        return cls(
            show_code=entity.show_code,
            show_quantity=entity.show_quantity,
            show_description=entity.show_description,
            show_unit_price=entity.show_unit_price,
            show_discount=entity.show_discount,
            show_vat=entity.show_vat,
            show_subtotal=entity.show_subtotal,
        )


class InvoiceDesignDto(BaseModel):
    template_preset: InvoiceTemplatePresetLiteral = "MINIMAL_PAPER"
    logo_data_url: str | None = None
    logo_size: LogoSizeLiteral = "MEDIUM"
    header_alignment: HeaderAlignmentLiteral = "LEFT"
    accent_color: str = Field(default="#5c3d59", min_length=7, max_length=7)
    font_scale: FontScaleLiteral = "NORMAL"
    table_border_style: TableBorderLiteral = "HORIZONTAL"
    paper_format: PaperFormatLiteral = "A4"
    show_party_details: bool = False
    show_account_balance: bool = False
    show_signature_box: bool = False
    show_payment_details: bool = False
    payment_details_text: str | None = Field(default=None, max_length=300)
    show_notes: bool = False
    show_footer_legend: bool = False
    footer_legend_text: str = Field(default=DEFAULT_FOOTER_LEGEND, max_length=300)
    sale_columns: InvoiceColumnsConfigDto = Field(default_factory=InvoiceColumnsConfigDto)
    purchase_columns: InvoiceColumnsConfigDto = Field(default_factory=InvoiceColumnsConfigDto)

    def to_entity(self) -> InvoiceDesignSettings:
        return InvoiceDesignSettings(
            template_preset=self.template_preset,
            logo_data_url=self.logo_data_url,
            logo_size=self.logo_size,
            header_alignment=self.header_alignment,
            accent_color=self.accent_color,
            font_scale=self.font_scale,
            table_border_style=self.table_border_style,
            paper_format=self.paper_format,
            show_party_details=self.show_party_details,
            show_account_balance=self.show_account_balance,
            show_signature_box=self.show_signature_box,
            show_payment_details=self.show_payment_details,
            payment_details_text=self.payment_details_text,
            show_notes=self.show_notes,
            show_footer_legend=self.show_footer_legend,
            footer_legend_text=self.footer_legend_text,
            sale_columns=self.sale_columns.to_entity(),
            purchase_columns=self.purchase_columns.to_entity(),
        )

    @classmethod
    def from_entity(cls, entity: InvoiceDesignSettings) -> "InvoiceDesignDto":
        return cls(
            template_preset=entity.template_preset,  # type: ignore[arg-type]
            logo_data_url=entity.logo_data_url,
            logo_size=entity.logo_size,  # type: ignore[arg-type]
            header_alignment=entity.header_alignment,  # type: ignore[arg-type]
            accent_color=entity.accent_color,
            font_scale=entity.font_scale,  # type: ignore[arg-type]
            table_border_style=entity.table_border_style,  # type: ignore[arg-type]
            paper_format=entity.paper_format,  # type: ignore[arg-type]
            show_party_details=entity.show_party_details,
            show_account_balance=entity.show_account_balance,
            show_signature_box=entity.show_signature_box,
            show_payment_details=entity.show_payment_details,
            payment_details_text=entity.payment_details_text,
            show_notes=entity.show_notes,
            show_footer_legend=entity.show_footer_legend,
            footer_legend_text=entity.footer_legend_text,
            sale_columns=InvoiceColumnsConfigDto.from_entity(entity.sale_columns),
            purchase_columns=InvoiceColumnsConfigDto.from_entity(entity.purchase_columns),
        )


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
    show_order_margin_preview: bool = True
    default_cash_account_id: UUID | None = None
    invoice_design: InvoiceDesignDto | None = None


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
    show_order_margin_preview: bool = True
    default_cash_account_id: UUID | None
    invoice_design: InvoiceDesignDto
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
            show_order_margin_preview=entity.show_order_margin_preview,
            default_cash_account_id=entity.default_cash_account_id,
            invoice_design=InvoiceDesignDto.from_entity(entity.invoice_design),
            updated_at=entity.updated_at,
        )


class AuditEventDto(BaseModel):
    occurred_at: datetime
    category: Literal["SALE", "PURCHASE", "CASH", "STOCK"]
    title: str
    detail: str
    actor_name: str
