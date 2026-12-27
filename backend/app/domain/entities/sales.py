"""Entidades de Dominio para Clientes (Kioscos) y Pedidos de Venta (HU-04, HU-05, RN-01)."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from app.domain.entities.catalog import quantize_money
from app.domain.entities.purchases import calculate_net_line_total, validate_discount_percent
from app.domain.enums import OrderDeliveryStatus, PaymentStatus
from app.domain.exceptions import BusinessRuleViolationError


@dataclass
class Customer:
    """Cliente (kiosco/comercio) con nombre obligatorio y contacto opcional (RF-08)."""

    name: str
    address: str | None = None
    phone: str | None = None
    email: str | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        self._apply_and_validate(self.name, self.address, self.phone, self.email)

    def update_details(
        self,
        name: str,
        address: str | None = None,
        phone: str | None = None,
        email: str | None = None,
    ) -> None:
        self._apply_and_validate(name, address, phone, email)

    def _apply_and_validate(
        self,
        name: str,
        address: str | None,
        phone: str | None,
        email: str | None,
    ) -> None:
        clean_name = name.strip()
        if len(clean_name) < 2:
            raise BusinessRuleViolationError(
                "El nombre del cliente debe tener al menos 2 caracteres."
            )
        clean_email = email.strip().lower() if email and email.strip() else None
        if clean_email is not None and (
            "@" not in clean_email or "." not in clean_email.split("@")[-1]
        ):
            raise BusinessRuleViolationError(
                "El email del cliente no tiene un formato válido."
            )

        self.name = clean_name
        self.address = address.strip() if address and address.strip() else None
        self.phone = phone.strip() if phone and phone.strip() else None
        self.email = clean_email


@dataclass
class SaleOrderLine:
    """Renglón de Pedido de Venta con precio editable, % descuento y foto de costo (RN-01)."""

    product_id: UUID
    quantity: int
    unit_price: Decimal
    discount_percent: Decimal = Decimal("0.00")
    unit_cost_snapshot: Decimal = Decimal("0.00")
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        if self.quantity <= 0:
            raise BusinessRuleViolationError(
                "La cantidad vendida de cada producto debe ser mayor a cero."
            )
        self.unit_price = quantize_money(Decimal(self.unit_price))
        if self.unit_price < Decimal("0.00"):
            raise BusinessRuleViolationError("El precio de venta no puede ser negativo.")
        self.discount_percent = validate_discount_percent(
            self.discount_percent, "descuento de línea"
        )
        self.unit_cost_snapshot = quantize_money(Decimal(self.unit_cost_snapshot))
        if self.unit_cost_snapshot < Decimal("0.00"):
            raise BusinessRuleViolationError("El costo histórico no puede ser negativo.")

    @property
    def line_total(self) -> Decimal:
        return calculate_net_line_total(self.unit_price, self.quantity, self.discount_percent)

    @property
    def line_cost_total(self) -> Decimal:
        return quantize_money(self.unit_cost_snapshot * Decimal(self.quantity))


@dataclass
class SaleOrder:
    """Agregado raíz de Pedido de Venta con numeración, descuentos, entrega y Cta. Cte."""

    customer_id: UUID
    lines: list[SaleOrderLine]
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
                "Un pedido de venta debe contener al menos un producto."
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
                "El descuento global no puede superar el subtotal del pedido de venta."
            )

        self.paid_amount = quantize_money(Decimal(self.paid_amount))
        if self.paid_amount < Decimal("0.00"):
            raise BusinessRuleViolationError("El monto cobrado no puede ser negativo.")
        if self.paid_amount > self.total_amount:
            raise BusinessRuleViolationError(
                "El monto cobrado no puede superar el total del pedido de venta."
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
    def total_cost_snapshot(self) -> Decimal:
        cost = sum((line.line_cost_total for line in self.lines), Decimal("0.00"))
        return quantize_money(cost)

    @property
    def payment_status(self) -> PaymentStatus:
        if self.total_amount == Decimal("0.00"):
            return PaymentStatus.PAID
        return PaymentStatus.from_amounts(self.total_amount, self.paid_amount)

    def confirm(self) -> None:
        if not self.delivery_status.can_transition_to(OrderDeliveryStatus.CONFIRMED):
            raise BusinessRuleViolationError(
                f"No se puede confirmar un pedido de venta en estado '{self.delivery_status}'."
            )
        self.delivery_status = OrderDeliveryStatus.CONFIRMED

    def mark_delivered(self) -> None:
        if not self.delivery_status.can_transition_to(OrderDeliveryStatus.DELIVERED):
            raise BusinessRuleViolationError(
                f"No se puede entregar un pedido de venta en estado '{self.delivery_status}'."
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
                "No se puede cancelar un pedido de venta que ya registra cobros."
            )
        self.delivery_status = OrderDeliveryStatus.CANCELLED

    def register_payment(self, amount: Decimal) -> Decimal:
        if self.delivery_status == OrderDeliveryStatus.CANCELLED:
            raise BusinessRuleViolationError(
                "No se pueden registrar cobros sobre un pedido cancelado."
            )
        clean_amount = quantize_money(Decimal(amount))
        if clean_amount <= Decimal("0.00"):
            raise BusinessRuleViolationError("El importe del cobro debe ser mayor a cero.")
        if clean_amount > self.remaining_amount:
            raise BusinessRuleViolationError(
                f"El cobro (${clean_amount}) supera el saldo pendiente de la factura "
                f"(${self.remaining_amount})."
            )
        self.paid_amount = quantize_money(self.paid_amount + clean_amount)
        return self.paid_amount
