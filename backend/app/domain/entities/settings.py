"""Entidad de Dominio SystemSettings para reglas comerciales y preferencias del ERP (#38)."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from app.domain.entities.catalog import quantize_money
from app.domain.enums import OrderDeliveryStatus
from app.domain.exceptions import BusinessRuleViolationError

ALLOWED_ROUNDING_STEPS = (1, 10, 50, 100)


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
    default_cash_account_id: UUID | None = None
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
        self.default_cash_account_id = default_cash_account_id
        self.updated_at = datetime.now(UTC)
        self._validate_and_normalize()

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
