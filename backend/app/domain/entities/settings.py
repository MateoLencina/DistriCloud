"""Entidad de Dominio SystemSettings y diseño de comprobantes para Ajustes del ERP (#38, #40)."""

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from app.domain.entities.catalog import quantize_money
from app.domain.enums import OrderDeliveryStatus
from app.domain.exceptions import BusinessRuleViolationError

ALLOWED_ROUNDING_STEPS = (1, 10, 50, 100)
ALLOWED_INVOICE_PRESETS = (
    "MINIMAL_PAPER",
    "CLASSIC_ODOO",
    "COMPACT_WHOLESALE",
    "MODERN_BRAND",
    "THERMAL_80MM",
)
ALLOWED_LOGO_SIZES = ("SMALL", "MEDIUM", "LARGE")
ALLOWED_HEADER_ALIGNMENTS = ("LEFT", "CENTER", "RIGHT")
ALLOWED_FONT_SCALES = ("COMPACT", "NORMAL", "LARGE")
ALLOWED_TABLE_BORDERS = ("FULL_GRID", "HORIZONTAL", "MINIMAL")
ALLOWED_PAPER_FORMATS = ("A4", "A5", "THERMAL_80MM")

DEFAULT_FOOTER_LEGEND = (
    "Controlar la mercadería al momento de la entrega. "
    "Documento válido según régimen aplicable."
)
MAX_LOGO_DATA_URL_LENGTH = 350_000
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


@dataclass
class InvoiceColumnsConfig:
    """Columnas visibles por defecto en la tabla de ítems de un comprobante."""

    show_code: bool = True
    show_quantity: bool = True
    show_description: bool = True
    show_unit_price: bool = True
    show_discount: bool = True
    show_vat: bool = False
    show_subtotal: bool = True

    def __post_init__(self) -> None:
        if not any(
            (
                self.show_code,
                self.show_quantity,
                self.show_description,
                self.show_unit_price,
                self.show_discount,
                self.show_vat,
                self.show_subtotal,
            )
        ):
            raise BusinessRuleViolationError(
                "El comprobante debe tener al menos una columna de producto visible."
            )

    def to_dict(self) -> dict[str, bool]:
        return {
            "show_code": bool(self.show_code),
            "show_quantity": bool(self.show_quantity),
            "show_description": bool(self.show_description),
            "show_unit_price": bool(self.show_unit_price),
            "show_discount": bool(self.show_discount),
            "show_vat": bool(self.show_vat),
            "show_subtotal": bool(self.show_subtotal),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None) -> "InvoiceColumnsConfig":
        if not raw:
            return cls()
        return cls(
            show_code=bool(raw.get("show_code", True)),
            show_quantity=bool(raw.get("show_quantity", True)),
            show_description=bool(raw.get("show_description", True)),
            show_unit_price=bool(raw.get("show_unit_price", True)),
            show_discount=bool(raw.get("show_discount", True)),
            show_vat=bool(raw.get("show_vat", False)),
            show_subtotal=bool(raw.get("show_subtotal", True)),
        )


@dataclass
class InvoiceDesignSettings:
    """Preferencias visuales, de bloques y formato de papel para impresión de comprobantes."""

    template_preset: str = "MINIMAL_PAPER"
    logo_data_url: str | None = None
    logo_size: str = "MEDIUM"
    header_alignment: str = "LEFT"
    accent_color: str = "#5c3d59"
    font_scale: str = "NORMAL"
    table_border_style: str = "HORIZONTAL"
    paper_format: str = "A4"
    show_party_details: bool = False
    show_account_balance: bool = False
    show_signature_box: bool = False
    show_payment_details: bool = False
    payment_details_text: str | None = None
    show_notes: bool = False
    show_footer_legend: bool = False
    footer_legend_text: str = DEFAULT_FOOTER_LEGEND
    sale_columns: InvoiceColumnsConfig = field(default_factory=InvoiceColumnsConfig)
    purchase_columns: InvoiceColumnsConfig = field(default_factory=InvoiceColumnsConfig)

    def __post_init__(self) -> None:
        self._validate_and_normalize()

    def _validate_and_normalize(self) -> None:
        self.template_preset = self.template_preset.strip().upper()
        if self.template_preset not in ALLOWED_INVOICE_PRESETS:
            raise BusinessRuleViolationError("La plantilla de comprobante elegida no es válida.")

        self.logo_size = self.logo_size.strip().upper()
        if self.logo_size not in ALLOWED_LOGO_SIZES:
            raise BusinessRuleViolationError("El tamaño del logo debe ser SMALL, MEDIUM o LARGE.")

        self.header_alignment = self.header_alignment.strip().upper()
        if self.header_alignment not in ALLOWED_HEADER_ALIGNMENTS:
            raise BusinessRuleViolationError(
                "La alineación del encabezado debe ser LEFT, CENTER o RIGHT."
            )

        clean_color = self.accent_color.strip().lower()
        if not HEX_COLOR_RE.match(clean_color):
            raise BusinessRuleViolationError(
                "El color principal del comprobante debe estar en formato hexadecimal (#RRGGBB)."
            )
        self.accent_color = clean_color

        self.font_scale = self.font_scale.strip().upper()
        if self.font_scale not in ALLOWED_FONT_SCALES:
            raise BusinessRuleViolationError(
                "El tamaño de letra debe ser COMPACT, NORMAL o LARGE."
            )

        self.table_border_style = self.table_border_style.strip().upper()
        if self.table_border_style not in ALLOWED_TABLE_BORDERS:
            raise BusinessRuleViolationError(
                "El estilo de bordes de tabla debe ser FULL_GRID, HORIZONTAL o MINIMAL."
            )

        self.paper_format = self.paper_format.strip().upper()
        if self.paper_format not in ALLOWED_PAPER_FORMATS:
            raise BusinessRuleViolationError(
                "El formato de hoja debe ser A4, A5 o THERMAL_80MM."
            )

        if self.logo_data_url is not None:
            clean_logo = self.logo_data_url.strip()
            if not clean_logo:
                self.logo_data_url = None
            else:
                if not clean_logo.startswith("data:image/"):
                    raise BusinessRuleViolationError(
                        "El logo del negocio debe ser una imagen válida (data:image/...)."
                    )
                if len(clean_logo) > MAX_LOGO_DATA_URL_LENGTH:
                    raise BusinessRuleViolationError(
                        "La imagen del logo supera el tamaño máximo permitido (350 KB)."
                    )
                self.logo_data_url = clean_logo

        self.payment_details_text = (
            self.payment_details_text.strip()[:300]
            if self.payment_details_text and self.payment_details_text.strip()
            else None
        )
        clean_legend = (self.footer_legend_text or "").strip()
        self.footer_legend_text = clean_legend[:300] if clean_legend else DEFAULT_FOOTER_LEGEND

    def to_dict(self) -> dict[str, Any]:
        return {
            "template_preset": self.template_preset,
            "logo_data_url": self.logo_data_url,
            "logo_size": self.logo_size,
            "header_alignment": self.header_alignment,
            "accent_color": self.accent_color,
            "font_scale": self.font_scale,
            "table_border_style": self.table_border_style,
            "paper_format": self.paper_format,
            "show_party_details": bool(self.show_party_details),
            "show_account_balance": bool(self.show_account_balance),
            "show_signature_box": bool(self.show_signature_box),
            "show_payment_details": bool(self.show_payment_details),
            "payment_details_text": self.payment_details_text,
            "show_notes": bool(self.show_notes),
            "show_footer_legend": bool(self.show_footer_legend),
            "footer_legend_text": self.footer_legend_text,
            "sale_columns": self.sale_columns.to_dict(),
            "purchase_columns": self.purchase_columns.to_dict(),
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None) -> "InvoiceDesignSettings":
        if not raw:
            return cls()
        return cls(
            template_preset=str(raw.get("template_preset", "MINIMAL_PAPER")),
            logo_data_url=raw.get("logo_data_url"),
            logo_size=str(raw.get("logo_size", "MEDIUM")),
            header_alignment=str(raw.get("header_alignment", "LEFT")),
            accent_color=str(raw.get("accent_color", "#5c3d59")),
            font_scale=str(raw.get("font_scale", "NORMAL")),
            table_border_style=str(raw.get("table_border_style", "HORIZONTAL")),
            paper_format=str(raw.get("paper_format", "A4")),
            show_party_details=bool(raw.get("show_party_details", False)),
            show_account_balance=bool(raw.get("show_account_balance", False)),
            show_signature_box=bool(raw.get("show_signature_box", False)),
            show_payment_details=bool(raw.get("show_payment_details", False)),
            payment_details_text=raw.get("payment_details_text"),
            show_notes=bool(raw.get("show_notes", False)),
            show_footer_legend=bool(raw.get("show_footer_legend", False)),
            footer_legend_text=str(raw.get("footer_legend_text", DEFAULT_FOOTER_LEGEND)),
            sale_columns=InvoiceColumnsConfig.from_dict(raw.get("sale_columns")),
            purchase_columns=InvoiceColumnsConfig.from_dict(raw.get("purchase_columns")),
        )


@dataclass
class SystemSettings:
    """Configuración global del negocio (singleton por instancia DistriCloud)."""

    company_name: str = "DistriCloud"
    company_phone: str | None = None
    company_address: str | None = None
    company_email: str | None = None
    default_margin_percent: Decimal = Decimal("30.00")
    price_rounding_step: int = 1
    allow_negative_stock_delivery: bool = True
    default_min_stock_alert: int = 0
    default_order_initial_status: OrderDeliveryStatus = OrderDeliveryStatus.DRAFT
    sale_order_prefix: str = "S"
    purchase_order_prefix: str = "P"
    hide_cancelled_orders_by_default: bool = True
    show_order_margin_preview: bool = True
    default_cash_account_id: UUID | None = None
    invoice_design: InvoiceDesignSettings = field(default_factory=InvoiceDesignSettings)
    id: UUID = field(default_factory=uuid4)
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        self._validate_and_normalize()

    def update(
        self,
        *,
        company_name: str,
        company_phone: str | None,
        company_address: str | None,
        company_email: str | None,
        default_margin_percent: Decimal,
        price_rounding_step: int,
        allow_negative_stock_delivery: bool,
        default_min_stock_alert: int,
        default_order_initial_status: OrderDeliveryStatus,
        sale_order_prefix: str,
        purchase_order_prefix: str,
        hide_cancelled_orders_by_default: bool,
        default_cash_account_id: UUID | None,
        show_order_margin_preview: bool = True,
        invoice_design: InvoiceDesignSettings | None = None,
    ) -> None:
        self.company_name = company_name
        self.company_phone = company_phone
        self.company_address = company_address
        self.company_email = company_email
        self.default_margin_percent = default_margin_percent
        self.price_rounding_step = price_rounding_step
        self.allow_negative_stock_delivery = allow_negative_stock_delivery
        self.default_min_stock_alert = default_min_stock_alert
        self.default_order_initial_status = default_order_initial_status
        self.sale_order_prefix = sale_order_prefix
        self.purchase_order_prefix = purchase_order_prefix
        self.hide_cancelled_orders_by_default = hide_cancelled_orders_by_default
        self.show_order_margin_preview = bool(show_order_margin_preview)
        self.default_cash_account_id = default_cash_account_id
        if invoice_design is not None:
            self.invoice_design = invoice_design
        self.updated_at = datetime.now(UTC)
        self._validate_and_normalize()

    def update_invoice_design(self, design: InvoiceDesignSettings) -> None:
        self.invoice_design = design
        self.updated_at = datetime.now(UTC)

    def _validate_and_normalize(self) -> None:
        clean_name = self.company_name.strip()
        if len(clean_name) < 2:
            raise BusinessRuleViolationError(
                "El nombre comercial del negocio debe tener al menos 2 caracteres."
            )
        self.company_name = clean_name[:120]

        self.company_phone = (
            self.company_phone.strip()[:60]
            if self.company_phone and self.company_phone.strip()
            else None
        )
        self.company_address = (
            self.company_address.strip()[:200]
            if self.company_address and self.company_address.strip()
            else None
        )
        clean_email = (
            self.company_email.strip().lower()
            if self.company_email and self.company_email.strip()
            else None
        )
        if clean_email is not None and (
            "@" not in clean_email or "." not in clean_email.split("@")[-1]
        ):
            raise BusinessRuleViolationError(
                "El correo electrónico del negocio no tiene un formato válido."
            )
        self.company_email = clean_email

        margin = quantize_money(Decimal(self.default_margin_percent))
        if margin < Decimal("0.00"):
            raise BusinessRuleViolationError(
                "El porcentaje de margen sugerido no puede ser negativo."
            )
        self.default_margin_percent = margin

        if self.price_rounding_step not in ALLOWED_ROUNDING_STEPS:
            raise BusinessRuleViolationError(
                "El paso de redondeo debe ser 1 (sin redondeo), 10, 50 o 100."
            )

        if self.default_min_stock_alert < 0:
            raise BusinessRuleViolationError(
                "El stock mínimo para alertas no puede ser negativo."
            )

        if self.default_order_initial_status not in (
            OrderDeliveryStatus.DRAFT,
            OrderDeliveryStatus.CONFIRMED,
        ):
            raise BusinessRuleViolationError(
                "El estado inicial por defecto de pedidos debe ser DRAFT o CONFIRMED."
            )

        s_pref = self.sale_order_prefix.strip().upper()
        p_pref = self.purchase_order_prefix.strip().upper()
        if not s_pref or len(s_pref) > 10:
            raise BusinessRuleViolationError(
                "El prefijo de pedidos de venta debe tener entre 1 y 10 caracteres."
            )
        if not p_pref or len(p_pref) > 10:
            raise BusinessRuleViolationError(
                "El prefijo de pedidos de compra debe tener entre 1 y 10 caracteres."
            )
        self.sale_order_prefix = s_pref
        self.purchase_order_prefix = p_pref
