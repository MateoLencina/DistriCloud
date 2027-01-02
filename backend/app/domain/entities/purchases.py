"""Entidades de Dominio para Proveedores y Pedidos de Compra con descuentos (HU-02)."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from app.domain.entities.catalog import quantize_money
from app.domain.entities.fiscal import (
    normalize_and_validate_tax_id,
    split_net_and_vat_from_final,
    validate_vat_rate,
)
from app.domain.enums import (
    ArgentineInvoiceType,
    OrderDeliveryStatus,
    PaymentStatus,
    TaxCondition,
)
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
    """Proveedor de mercadería (solo nombre obligatorio; CUIT y condición IVA opcionales)."""

    name: str
    city: str | None = None
    tax_id: str | None = None
    tax_condition: TaxCondition | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        if len(self.name) < 2:
            raise BusinessRuleViolationError(
                "El nombre del proveedor debe tener al menos 2 caracteres."
            )
        self.city = self.city.strip()[:100] if self.city and self.city.strip() else None
        self.tax_id = normalize_and_validate_tax_id(self.tax_id)

    def update_details(
        self,
        new_name: str,
        tax_id: str | None = None,
        tax_condition: TaxCondition | None = None,
        city: str | None = None,
    ) -> None:
        cleaned = new_name.strip()
        if len(cleaned) < 2:
            raise BusinessRuleViolationError(
                "El nombre del proveedor debe tener al menos 2 caracteres."
            )
        self.tax_id = normalize_and_validate_tax_id(tax_id)
        self.tax_condition = tax_condition
        self.city = city.strip()[:100] if city and city.strip() else None
        self.name = cleaned

    def rename(self, new_name: str) -> None:
        self.update_details(
            new_name,
            tax_id=self.tax_id,
            tax_condition=self.tax_condition,
            city=self.city,
        )


@dataclass
class PurchaseOrderLine:
    """Renglón de un Pedido de Compra con cantidad, costo editable y % descuento opcional."""

    product_id: UUID
    quantity: int
    unit_cost: Decimal
    discount_percent: Decimal = Decimal("0.00")
    vat_rate: Decimal = Decimal("21.00")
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
        self.vat_rate = validate_vat_rate(self.vat_rate)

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
    invoice_type: ArgentineInvoiceType = ArgentineInvoiceType.COMPROBANTE_X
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

    def effective_line_unit_cost(self, line: PurchaseOrderLine) -> Decimal:
        """Costo unitario neto real con % dto. de línea y prorrateo de dto. global (#56)."""
        line_factor = Decimal("1") - (line.discount_percent / Decimal("100"))
        unit_after_line_disc = line.unit_cost * line_factor
        if self.subtotal_amount <= Decimal("0.00"):
            return quantize_money(unit_after_line_disc)
        global_ratio = self.total_amount / self.subtotal_amount
        return quantize_money(unit_after_line_disc * global_ratio)

    @property
    def net_amount(self) -> Decimal:
        if self.invoice_type in (
            ArgentineInvoiceType.COMPROBANTE_X,
            ArgentineInvoiceType.FACTURA_C,
        ):
            return self.total_amount
        ratio = (
            (self.total_amount / self.subtotal_amount)
            if self.subtotal_amount > Decimal("0.00")
            else Decimal("1")
        )
        net_sum = Decimal("0.00")
        for line in self.lines:
            line_final = quantize_money(line.line_total * ratio)
            line_net, _ = split_net_and_vat_from_final(line_final, line.vat_rate)
            net_sum = quantize_money(net_sum + line_net)
        return net_sum

    @property
    def vat_amount(self) -> Decimal:
        return quantize_money(self.total_amount - self.net_amount)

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

    def update_details(
        self,
        *,
        supplier_id: UUID,
        lines: list[PurchaseOrderLine],
        invoice_type: ArgentineInvoiceType,
        global_discount_percent: Decimal = Decimal("0.00"),
        global_discount_amount: Decimal = Decimal("0.00"),
        notes: str | None = None,
    ) -> None:
        if self.delivery_status in (
            OrderDeliveryStatus.DELIVERED,
            OrderDeliveryStatus.CANCELLED,
        ):
            raise BusinessRuleViolationError(
                "No se puede editar un pedido de compra en estado Entregado o Cancelado."
            )
        if not lines:
            raise BusinessRuleViolationError(
                "Un pedido de compra debe contener al menos un producto."
            )

        clean_pct = validate_discount_percent(global_discount_percent, "descuento global")
        clean_fixed = quantize_money(Decimal(global_discount_amount))
        if clean_fixed < Decimal("0.00"):
            raise BusinessRuleViolationError(
                "El monto fijo de descuento no puede ser negativo."
            )

        new_subtotal = quantize_money(
            sum((line.line_total for line in lines), Decimal("0.00"))
        )
        new_discount = quantize_money(
            new_subtotal * (clean_pct / Decimal("100")) + clean_fixed
        )
        if new_discount > new_subtotal:
            raise BusinessRuleViolationError(
                "El descuento global no puede superar el subtotal del pedido."
            )
        new_total = quantize_money(new_subtotal - new_discount)
        if self.paid_amount > new_total:
            raise BusinessRuleViolationError(
                f"El nuevo total (${new_total}) no puede ser menor al monto ya pagado "
                f"(${self.paid_amount})."
            )

        self.supplier_id = supplier_id
        self.lines = lines
        self.invoice_type = invoice_type
        self.global_discount_percent = clean_pct
        self.global_discount_amount = clean_fixed
        self.notes = notes.strip() or None if notes is not None else None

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

    def revert_payment(self, amount: Decimal) -> Decimal:
        """Revierte un pago eliminado de Cajas reabriendo el saldo pendiente del pedido (#62)."""
        clean_amount = quantize_money(Decimal(amount))
        if clean_amount <= Decimal("0.00"):
            return self.paid_amount
        self.paid_amount = max(
            Decimal("0.00"),
            quantize_money(self.paid_amount - clean_amount),
        )
        return self.paid_amount
