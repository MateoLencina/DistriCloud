"""Entidades de Dominio para Proveedores y Pedidos de Compra con descuentos (HU-02)."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from app.domain.entities.catalog import quantize_money
from app.domain.enums import OrderDeliveryStatus, PaymentStatus
from app.domain.exceptions import BusinessRuleViolationError


def validate_discount_percent(percent: Decimal, label: str = "descuento") -> Decimal:
    """Valida que un porcentaje de descuento esté entre 0% y 100%."""
    clean = quantize_money(Decimal(percent))
    if clean < Decimal("0.00") or clean > Decimal("100.00"):
        raise BusinessRuleViolationError(
            f"El porcentaje de {label} debe estar entre 0 y 100."
        )
    return clean


def calculate_net_line_total(
    unit_amount: Decimal, quantity: int, discount_percent: Decimal
) -> Decimal:
    """Calcula Cantidad * PrecioUnitario * (1 - %Descuento / 100)."""
    gross = Decimal(unit_amount) * Decimal(quantity)
    factor = Decimal("1") - (Decimal(discount_percent) / Decimal("100"))
    return quantize_money(gross * factor)


@dataclass
class Supplier:
    """Proveedor de mercadería de la distribuidora (únicamente nombre obligatorio, RF-05)."""

    name: str
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        if len(self.name) < 2:
            raise BusinessRuleViolationError(
                "El nombre del proveedor debe tener al menos 2 caracteres."
            )

    def rename(self, new_name: str) -> None:
        cleaned = new_name.strip()
        if len(cleaned) < 2:
            raise BusinessRuleViolationError(
                "El nombre del proveedor debe tener al menos 2 caracteres."
            )
        self.name = cleaned


@dataclass
class PurchaseOrderLine:
    """Renglón de un Pedido de Compra con cantidad, costo editable y % descuento opcional."""

    product_id: UUID
    quantity: int
    unit_cost: Decimal
    discount_percent: Decimal = Decimal("0.00")
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        if self.quantity <= 0:
            raise BusinessRuleViolationError(
                "La cantidad de cada producto en el pedido debe ser mayor a cero."
            )
        self.unit_cost = quantize_money(Decimal(self.unit_cost))
        if self.unit_cost < Decimal("0.00"):
            raise BusinessRuleViolationError("El costo unitario no puede ser negativo.")
        self.discount_percent = validate_discount_percent(
            self.discount_percent, "descuento de línea"
        )

    @property
    def line_total(self) -> Decimal:
        return calculate_net_line_total(self.unit_cost, self.quantity, self.discount_percent)


@dataclass
class PurchaseOrder:
    """Agregado raíz de Pedido de Compra con numeración correlativa, estados y descuentos."""

    supplier_id: UUID
    lines: list[PurchaseOrderLine]
    created_by_id: UUID
    order_number: str = ""
    global_discount_percent: Decimal = Decimal("0.00")
    global_discount_amount: Decimal = Decimal("0.00")
    delivery_status: OrderDeliveryStatus = OrderDeliveryStatus.DRAFT
    paid_amount: Decimal = Decimal("0.00")
    notes: str | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    delivered_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.lines:
            raise BusinessRuleViolationError(
                "Un pedido de compra debe contener al menos un producto."
            )
        self.global_discount_percent = validate_discount_percent(
            self.global_discount_percent, "descuento global"
        )
        self.global_discount_amount = quantize_money(Decimal(self.global_discount_amount))
        if self.global_discount_amount < Decimal("0.00"):
            raise BusinessRuleViolationError(
                "El monto fijo de descuento no puede ser negativo."
            )
        if self.discount_amount > self.subtotal_amount:
            raise BusinessRuleViolationError(
                "El descuento global no puede superar el subtotal del pedido."
            )

        self.paid_amount = quantize_money(Decimal(self.paid_amount))
        if self.paid_amount < Decimal("0.00"):
            raise BusinessRuleViolationError("El monto pagado no puede ser negativo.")
        if self.paid_amount > self.total_amount:
            raise BusinessRuleViolationError(
                "El monto pagado no puede superar el total del pedido de compra."
            )
        if self.notes is not None:
            self.notes = self.notes.strip() or None
        self.order_number = self.order_number.strip()

    @property
    def subtotal_amount(self) -> Decimal:
        subtotal = sum((line.line_total for line in self.lines), Decimal("0.00"))
        return quantize_money(subtotal)

    @property
    def discount_amount(self) -> Decimal:
        pct_disc = self.subtotal_amount * (self.global_discount_percent / Decimal("100"))
        return quantize_money(pct_disc + self.global_discount_amount)

    @property
    def total_amount(self) -> Decimal:
        return quantize_money(self.subtotal_amount - self.discount_amount)

    @property
    def remaining_amount(self) -> Decimal:
        if self.delivery_status == OrderDeliveryStatus.CANCELLED:
            return Decimal("0.00")
        return quantize_money(self.total_amount - self.paid_amount)

    @property
    def payment_status(self) -> PaymentStatus:
        if self.total_amount == Decimal("0.00"):
            return PaymentStatus.PAID
        return PaymentStatus.from_amounts(self.total_amount, self.paid_amount)

    def confirm(self) -> None:
        if not self.delivery_status.can_transition_to(OrderDeliveryStatus.CONFIRMED):
            raise BusinessRuleViolationError(
                f"No se puede confirmar un pedido de compra en estado '{self.delivery_status}'."
            )
        self.delivery_status = OrderDeliveryStatus.CONFIRMED

    def mark_delivered(self) -> None:
        if not self.delivery_status.can_transition_to(OrderDeliveryStatus.DELIVERED):
            raise BusinessRuleViolationError(
                f"No se puede marcar como entregado un pedido en estado '{self.delivery_status}'."
            )
        self.delivery_status = OrderDeliveryStatus.DELIVERED
        self.delivered_at = datetime.now(UTC)

    def cancel(self) -> None:
        if not self.delivery_status.can_transition_to(OrderDeliveryStatus.CANCELLED):
            raise BusinessRuleViolationError(
                f"No se puede cancelar un pedido en estado '{self.delivery_status}'."
            )
        if self.paid_amount > Decimal("0.00"):
            raise BusinessRuleViolationError(
                "No se puede cancelar un pedido de compra que ya registra pagos."
            )
        self.delivery_status = OrderDeliveryStatus.CANCELLED

    def register_payment(self, amount: Decimal) -> Decimal:
        if self.delivery_status == OrderDeliveryStatus.CANCELLED:
            raise BusinessRuleViolationError(
                "No se pueden registrar pagos sobre un pedido cancelado."
            )
        clean_amount = quantize_money(Decimal(amount))
        if clean_amount <= Decimal("0.00"):
            raise BusinessRuleViolationError("El importe del pago debe ser mayor a cero.")
        if clean_amount > self.remaining_amount:
            raise BusinessRuleViolationError(
                f"El pago (${clean_amount}) supera el saldo pendiente del pedido "
                f"(${self.remaining_amount})."
            )
        self.paid_amount = quantize_money(self.paid_amount + clean_amount)
        return self.paid_amount
