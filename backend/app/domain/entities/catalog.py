"""Entidades de Dominio para Catálogo (Category, Product) y Kardex (StockMovement)."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4

from app.domain.enums import StockMovementType
from app.domain.exceptions import BusinessRuleViolationError

TWO_DECIMALS = Decimal("0.01")


def quantize_money(value: Decimal) -> Decimal:
    """Redondea importes y porcentajes exactamente a 2 decimales comerciales (RN-04)."""
    return value.quantize(TWO_DECIMALS, rounding=ROUND_HALF_UP)


def round_commercial_sale_price(value: Decimal) -> Decimal:
    """Redondea un precio de venta sugerido hacia terminación $00 o $50 (#54).

    - Entre $00 y $15: redondea hacia abajo a $00 (ej. $714 -> $700).
    - Entre $65 y $99: redondea hacia arriba al siguiente $00 (ej. $1366 -> $1400).
    - Entre $16 y $64: redondea a $50 de esa centena (ej. $460 -> $450, $6732 -> $6750).
    """
    clean = quantize_money(Decimal(value))
    if clean <= Decimal("0.00"):
        return Decimal("0.00")

    whole_pesos = int(clean.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    hundreds_base = (whole_pesos // 100) * 100
    rem = whole_pesos % 100

    if rem <= 15:
        rounded = hundreds_base
    elif rem >= 65:
        rounded = hundreds_base + 100
    else:
        rounded = hundreds_base + 50

    if rounded == 0:
        return clean
    return quantize_money(Decimal(rounded))


@dataclass
class Category:
    """Categoría de agrupación de productos de la distribuidora."""

    name: str
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        if len(self.name) < 2:
            raise BusinessRuleViolationError(
                "El nombre de la categoría debe tener al menos 2 caracteres."
            )


@dataclass
class Product:
    """Producto comercializado por la distribuidora con doble costo comparativo (RF-03)."""

    code: str
    name: str
    category_id: UUID | None = None
    cost_price_1: Decimal = Decimal("0.00")
    cost_price_2: Decimal | None = None
    margin_percent: Decimal = Decimal("0.00")
    sale_price: Decimal | None = None
    vat_rate: Decimal = Decimal("21.00")
    current_stock: int = 0
    is_active: bool = True
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        self.code = self.code.strip().upper()
        self.name = self.name.strip()

        if not self.code:
            raise BusinessRuleViolationError("El código del producto es obligatorio.")
        if len(self.name) < 2:
            raise BusinessRuleViolationError(
                "El nombre del producto debe tener al menos 2 caracteres."
            )

        self.cost_price_1 = quantize_money(Decimal(self.cost_price_1))
        if self.cost_price_1 < Decimal("0.00"):
            raise BusinessRuleViolationError("El precio de costo 1 no puede ser negativo.")

        if self.cost_price_2 is not None:
            self.cost_price_2 = quantize_money(Decimal(self.cost_price_2))
            if self.cost_price_2 < Decimal("0.00"):
                raise BusinessRuleViolationError("El precio de costo 2 no puede ser negativo.")

        self.margin_percent = quantize_money(Decimal(self.margin_percent))
        if self.margin_percent < Decimal("0.00"):
            raise BusinessRuleViolationError("El porcentaje de margen no puede ser negativo.")

        if self.sale_price is None:
            self.sale_price = self.suggested_sale_price
        else:
            self.sale_price = quantize_money(Decimal(self.sale_price))
            if self.sale_price < Decimal("0.00"):
                raise BusinessRuleViolationError("El precio de venta no puede ser negativo.")

        self.vat_rate = quantize_money(Decimal(self.vat_rate))
        if self.vat_rate not in (
            Decimal("0.00"),
            Decimal("10.50"),
            Decimal("21.00"),
            Decimal("27.00"),
        ):
            raise BusinessRuleViolationError(
                "La alícuota de IVA debe ser 0%, 10.5%, 21% o 27%."
            )

    @staticmethod
    def calculate_suggested_sale_price(cost: Decimal, margin_percent: Decimal) -> Decimal:
        """Calcula Costo * (1 + Margen% / 100) con precisión decimal exacta."""
        multiplier = Decimal("1") + (Decimal(margin_percent) / Decimal("100"))
        return quantize_money(Decimal(cost) * multiplier)

    @property
    def suggested_sale_price(self) -> Decimal:
        """Precio sugerido antes del redondeo manual del socio."""
        return self.calculate_suggested_sale_price(self.cost_price_1, self.margin_percent)

    def apply_stock_delta(self, quantity_delta: int) -> int:
        """Aplica variación auditable de stock permitiendo negativo para no frenar ventas."""
        if quantity_delta == 0:
            raise BusinessRuleViolationError(
                "La variación de stock debe ser distinta de cero."
            )
        self.current_stock = self.current_stock + quantity_delta
        return self.current_stock


@dataclass
class StockMovement:
    """Registro inmutable de cada entrada o salida de unidades de un producto (RF-04, RN-03)."""

    product_id: UUID
    movement_type: StockMovementType
    quantity_delta: int
    resulting_stock: int
    created_by_id: UUID
    notes: str | None = None
    id: UUID = field(default_factory=uuid4)
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        if self.quantity_delta == 0:
            raise BusinessRuleViolationError(
                "El movimiento de stock no puede tener cantidad cero."
            )
        if self.notes is not None:
            self.notes = self.notes.strip() or None
