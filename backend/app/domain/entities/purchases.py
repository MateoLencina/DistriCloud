"""Entidades de Dominio para Proveedores y Pedidos de Compra (HU-02, HU-03, RN-02)."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from app.domain.entities.catalog import quantize_money
from app.domain.enums import OrderDeliveryStatus, PaymentStatus
from app.domain.exceptions import BusinessRuleViolationError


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
    """Renglón de un Pedido de Compra con cantidad y costo unitario pactado."""

    product_id: UUID
    quantity: int
    unit_cost: Decimal
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        if self.quantity <= 0:
            raise BusinessRuleViolationError(
                "La cantidad de cada producto en el pedido debe ser mayor a cero."
            )
        self.unit_cost = quantize_money(Decimal(self.unit_cost))
        if self.unit_cost < Decimal("0.00"):
            raise BusinessRuleViolationError("El costo unitario no puede ser negativo.")

    @property
    def line_total(self) -> Decimal:
        return quantize_money(self.unit_cost * Decimal(self.quantity))


@dataclass
class PurchaseOrder:
    """Agregado raíz de Pedido de Compra (independencia Entrega/+Stock vs Pago/-Caja, RN-02)."""

    supplier_id: UUID
    lines: list[PurchaseOrderLine]
    created_by_id: UUID
    delivery_status: OrderDeliveryStatus = OrderDeliveryStatus.CONFIRMED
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
        self.paid_amount = quantize_money(Decimal(self.paid_amount))
        if self.paid_amount < Decimal("0.00"):
            raise BusinessRuleViolationError("El monto pagado no puede ser negativo.")
        if self.paid_amount > self.total_amount:
            raise BusinessRuleViolationError(
                "El monto pagado no puede superar el total del pedido de compra."
            )
        if self.notes is not None:
            self.notes = self.notes.strip() or None

    @property
    def total_amount(self) -> Decimal:
        total = sum((line.line_total for line in self.lines), Decimal("0.00"))
        return quantize_money(total)

    @property
    def remaining_amount(self) -> Decimal:
        return quantize_money(self.total_amount - self.paid_amount)

    @property
    def payment_status(self) -> PaymentStatus:
        if self.total_amount == Decimal("0.00"):
            return PaymentStatus.PAID
        return PaymentStatus.from_amounts(self.total_amount, self.paid_amount)

    def mark_delivered(self) -> None:
        """Transiciona de CONFIRMED a DELIVERED habilitando el ingreso de stock (RN-02)."""
        if not self.delivery_status.can_transition_to(OrderDeliveryStatus.DELIVERED):
            raise BusinessRuleViolationError(
                f"No se puede marcar como entregado un pedido en estado '{self.delivery_status}'."
            )
        self.delivery_status = OrderDeliveryStatus.DELIVERED
        self.delivered_at = datetime.now(UTC)

    def cancel(self) -> None:
        """Cancela un pedido aún no entregado y sin pagos registrados."""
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
        """Registra un pago parcial o total hacia el proveedor validando el saldo pendiente."""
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
