"""Entidad de Dominio Promotion para ofertas temporales, por bulto, MxN, rubro y factura (#44)."""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from app.domain.entities.catalog import quantize_money
from app.domain.enums import PromotionStatus, PromotionType
from app.domain.exceptions import BusinessRuleViolationError

ARGENTINA_TZ = timezone(timedelta(hours=-3))


def today_argentina() -> date:
    """Devuelve la fecha calendario actual en huso horario de Argentina (UTC-3)."""
    return datetime.now(ARGENTINA_TZ).date()


@dataclass
class Promotion:
    """Regla promocional con vigencia automática por fechas (no destruye el precio base)."""

    name: str
    promotion_type: PromotionType
    start_date: date
    end_date: date | None = None
    is_active: bool = True
    product_id: UUID | None = None
    category_id: UUID | None = None
    promo_price: Decimal | None = None
    min_quantity: int | None = None
    pack_price: Decimal | None = None
    pay_quantity: int | None = None
    discount_percent: Decimal | None = None
    threshold_amount: Decimal | None = None
    notes: str | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        self._validate_and_normalize()

    def effective_status(self, on_date: date | None = None) -> PromotionStatus:
        ref_day = on_date or today_argentina()
        if self.end_date is not None and ref_day > self.end_date:
            return PromotionStatus.EXPIRED
        if not self.is_active:
            return PromotionStatus.PAUSED
        if ref_day < self.start_date:
            return PromotionStatus.SCHEDULED
        return PromotionStatus.ACTIVE

    def is_currently_effective(self, on_date: date | None = None) -> bool:
        return self.effective_status(on_date) == PromotionStatus.ACTIVE

    def set_active(self, active: bool) -> None:
        self.is_active = bool(active)

    def update(
        self,
        *,
        name: str,
        promotion_type: PromotionType,
        start_date: date,
        end_date: date | None,
        is_active: bool,
        product_id: UUID | None,
        category_id: UUID | None,
        promo_price: Decimal | None,
        min_quantity: int | None,
        pack_price: Decimal | None,
        pay_quantity: int | None,
        discount_percent: Decimal | None,
        threshold_amount: Decimal | None,
        notes: str | None,
    ) -> None:
        self.name = name
        self.promotion_type = promotion_type
        self.start_date = start_date
        self.end_date = end_date
        self.is_active = is_active
        self.product_id = product_id
        self.category_id = category_id
        self.promo_price = promo_price
        self.min_quantity = min_quantity
        self.pack_price = pack_price
        self.pay_quantity = pay_quantity
        self.discount_percent = discount_percent
        self.threshold_amount = threshold_amount
        self.notes = notes
        self._validate_and_normalize()

    def _validate_and_normalize(self) -> None:
        clean_name = self.name.strip()
        if len(clean_name) < 2:
            raise BusinessRuleViolationError(
                "El nombre de la promoción debe tener al menos 2 caracteres."
            )
        self.name = clean_name[:140]

        if self.end_date is not None and self.end_date < self.start_date:
            raise BusinessRuleViolationError(
                "La fecha de fin de la oferta no puede ser anterior a la fecha de inicio."
            )

        self.notes = (
            self.notes.strip()[:255] if self.notes and self.notes.strip() else None
        )

        ptype = self.promotion_type

        if ptype == PromotionType.TEMPORARY_PRICE:
            if self.product_id is None:
                raise BusinessRuleViolationError(
                    "Seleccioná un producto para la oferta de precio temporal."
                )
            if self.promo_price is None or Decimal(self.promo_price) <= Decimal("0"):
                raise BusinessRuleViolationError(
                    "El precio de oferta temporal debe ser mayor a cero."
                )
            self.promo_price = quantize_money(Decimal(self.promo_price))
            self.category_id = None
            self.min_quantity = None
            self.pack_price = None
            self.pay_quantity = None
            self.discount_percent = None
            self.threshold_amount = None

        elif ptype == PromotionType.BULK_PRICE:
            if self.product_id is None:
                raise BusinessRuleViolationError(
                    "Seleccioná un producto para la oferta por bulto."
                )
            if self.min_quantity is None or self.min_quantity < 2:
                raise BusinessRuleViolationError(
                    "La cantidad por bulto debe ser de al menos 2 unidades."
                )
            if self.pack_price is None or Decimal(self.pack_price) <= Decimal("0"):
                raise BusinessRuleViolationError(
                    "El precio total del bulto debe ser mayor a cero."
                )
            self.pack_price = quantize_money(Decimal(self.pack_price))
            self.category_id = None
            self.promo_price = None
            self.pay_quantity = None
            self.discount_percent = None
            self.threshold_amount = None

        elif ptype == PromotionType.BUY_X_PAY_Y:
            if self.product_id is None:
                raise BusinessRuleViolationError(
                    "Seleccioná un producto para la promo Llevá X y Pagá Y."
                )
            if self.min_quantity is None or self.min_quantity < 2:
                raise BusinessRuleViolationError(
                    "La cantidad 'Llevá X' debe ser de al menos 2 unidades."
                )
            if (
                self.pay_quantity is None
                or self.pay_quantity < 1
                or self.pay_quantity >= self.min_quantity
            ):
                raise BusinessRuleViolationError(
                    "La cantidad 'Pagá Y' debe ser mayor a 0 y menor que 'Llevá X'."
                )
            self.category_id = None
            self.promo_price = None
            self.pack_price = None
            self.discount_percent = None
            self.threshold_amount = None

        elif ptype == PromotionType.CATEGORY_DISCOUNT:
            if self.category_id is None:
                raise BusinessRuleViolationError(
                    "Seleccioná una categoría para aplicar el descuento por rubro."
                )
            pct = (
                quantize_money(Decimal(self.discount_percent))
                if self.discount_percent is not None
                else Decimal("0")
            )
            if pct <= Decimal("0") or pct > Decimal("100"):
                raise BusinessRuleViolationError(
                    "El porcentaje de descuento debe estar entre 0.01% y 100%."
                )
            self.discount_percent = pct
            self.product_id = None
            self.promo_price = None
            self.min_quantity = None
            self.pack_price = None
            self.pay_quantity = None
            self.threshold_amount = None

        elif ptype == PromotionType.ORDER_THRESHOLD_DISCOUNT:
            if self.threshold_amount is None or Decimal(self.threshold_amount) <= Decimal("0"):
                raise BusinessRuleViolationError(
                    "El monto mínimo de factura para el descuento debe ser mayor a cero."
                )
            pct = (
                quantize_money(Decimal(self.discount_percent))
                if self.discount_percent is not None
                else Decimal("0")
            )
            if pct <= Decimal("0") or pct > Decimal("100"):
                raise BusinessRuleViolationError(
                    "El porcentaje de descuento por monto debe estar entre 0.01% y 100%."
                )
            self.threshold_amount = quantize_money(Decimal(self.threshold_amount))
            self.discount_percent = pct
            self.product_id = None
            self.category_id = None
            self.promo_price = None
            self.min_quantity = None
            self.pack_price = None
            self.pay_quantity = None
