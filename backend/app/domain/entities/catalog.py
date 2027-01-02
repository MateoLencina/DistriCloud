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
    """Categoría o subcategoría jerárquica de productos de la distribuidora (#62)."""

    name: str
    parent_id: UUID | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        self._apply_and_validate(self.name, self.parent_id)

    def update_details(self, name: str, parent_id: UUID | None = None) -> None:
        self._apply_and_validate(name, parent_id)

    def _apply_and_validate(self, name: str, parent_id: UUID | None) -> None:
        clean_name = name.strip()
        if len(clean_name) < 2:
            raise BusinessRuleViolationError(
                "El nombre de la categoría debe tener al menos 2 caracteres."
            )
        if parent_id is not None and parent_id == self.id:
            raise BusinessRuleViolationError(
                "Una categoría no puede ser subcategoría de sí misma."
            )
        self.name = clean_name
        self.parent_id = parent_id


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
            if self.margin_percent >= Decimal("100.00"):
                raise BusinessRuleViolationError(
                    "El porcentaje de margen sobre precio de venta debe ser menor a 100%."
                )
            self.sale_price = self.suggested_sale_price
        else:
            self.sale_price = quantize_money(Decimal(self.sale_price))
            if self.sale_price < Decimal("0.00"):
                raise BusinessRuleViolationError("El precio de venta no puede ser negativo.")
            if self.margin_percent >= Decimal("100.00"):
                self.margin_percent = max(Decimal("0.00"), self.sale_margin_percent)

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
    def calculate_margin_on_sale(cost: Decimal, sale_price: Decimal) -> Decimal:
        """Calcula ((Precio Venta - Costo) / Precio Venta) * 100 (#62)."""
        clean_sale = quantize_money(Decimal(sale_price))
        if clean_sale <= Decimal("0.00"):
            return Decimal("0.00")
        clean_cost = quantize_money(Decimal(cost))
        return quantize_money(((clean_sale - clean_cost) / clean_sale) * Decimal("100"))

    @staticmethod
    def calculate_suggested_sale_price(cost: Decimal, margin_percent: Decimal) -> Decimal:
        """Calcula Costo / (1 - Margen% / 100) sobre Precio de Venta (#62)."""
        pct = quantize_money(Decimal(margin_percent))
        divisor = Decimal("1") - (pct / Decimal("100"))
        if divisor <= Decimal("0.00"):
            raise BusinessRuleViolationError(
                "El porcentaje de margen sobre precio de venta debe ser menor a 100%."
            )
        return quantize_money(Decimal(cost) / divisor)

    @property
    def sale_margin_percent(self) -> Decimal:
        """Margen real efectivo sobre el Precio de Venta actual del producto (#62)."""
        assert self.sale_price is not None
        return self.calculate_margin_on_sale(self.cost_price_1, self.sale_price)

    @property
    def suggested_sale_price(self) -> Decimal:
        """Precio sugerido antes del redondeo manual del socio."""
        safe_pct = min(self.margin_percent, Decimal("99.99"))
        return self.calculate_suggested_sale_price(self.cost_price_1, safe_pct)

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
