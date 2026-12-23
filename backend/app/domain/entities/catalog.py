"""Entidades de Dominio para Catálogo (Category, Product) y Kardex (StockMovement)."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4

from app.domain.enums import StockMovementType
from app.domain.exceptions import BusinessRuleViolationError, InsufficientStockError

TWO_DECIMALS = Decimal("0.01")


def quantize_money(value: Decimal) -> Decimal:
    """Redondea importes y porcentajes exactamente a 2 decimales comerciales (RN-04)."""
    return value.quantize(TWO_DECIMALS, rounding=ROUND_HALF_UP)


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
        if self.current_stock < 0:
            raise BusinessRuleViolationError("El stock disponible no puede ser negativo.")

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
        """Aplica una variación auditable de stock validando que nunca quede negativo (RN-03)."""
        if quantity_delta == 0:
            raise BusinessRuleViolationError(
                "La variación de stock debe ser distinta de cero."
            )
        new_stock = self.current_stock + quantity_delta
        if new_stock < 0:
            raise InsufficientStockError(
                product_name=self.name,
                requested=abs(quantity_delta),
                available=self.current_stock,
            )
        self.current_stock = new_stock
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
        if self.resulting_stock < 0:
            raise BusinessRuleViolationError(
                "El stock resultante del movimiento no puede ser negativo."
            )
        if self.notes is not None:
            self.notes = self.notes.strip() or None
