"""Entidades de Dominio para Clientes (Kioscos) y Pedidos de Venta (HU-04, HU-05, RN-01)."""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from app.domain.entities.catalog import quantize_money
from app.domain.entities.fiscal import (
    normalize_and_validate_tax_id,
    split_net_and_vat_from_final,
    validate_vat_rate,
)
from app.domain.entities.purchases import calculate_net_line_total, validate_discount_percent
from app.domain.enums import (
    ArgentineInvoiceType,
    OrderDeliveryStatus,
    PaymentStatus,
    TaxCondition,
)
from app.domain.exceptions import BusinessRuleViolationError


@dataclass
class Customer:
    """Cliente (kiosco/comercio) con nombre obligatorio y datos fiscales/contacto opcionales."""

    name: str
    city: str | None = None
    address: str | None = None
    phone: str | None = None
    email: str | None = None
    tax_id: str | None = None
    tax_condition: TaxCondition | None = None
    price_list_id: UUID | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        self._apply_and_validate(
            self.name,
            self.address,
            self.phone,
            self.email,
            self.tax_id,
            self.tax_condition,
            self.city,
            self.price_list_id,
        )

    def update_details(
        self,
        name: str,
        address: str | None = None,
        phone: str | None = None,
        email: str | None = None,
        tax_id: str | None = None,
        tax_condition: TaxCondition | None = None,
        city: str | None = None,
        price_list_id: UUID | None = None,
    ) -> None:
        self._apply_and_validate(
            name,
            address,
            phone,
            email,
            tax_id,
            tax_condition,
            city,
            price_list_id,
        )

    def _apply_and_validate(
        self,
        name: str,
        address: str | None,
        phone: str | None,
        email: str | None,
        tax_id: str | None = None,
        tax_condition: TaxCondition | None = None,
        city: str | None = None,
        price_list_id: UUID | None = None,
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
        clean_tax_id = normalize_and_validate_tax_id(tax_id)

        self.name = clean_name
        self.city = city.strip()[:100] if city and city.strip() else None
        self.address = address.strip() if address and address.strip() else None
        self.phone = phone.strip() if phone and phone.strip() else None
        self.email = clean_email
        self.tax_id = clean_tax_id
        self.tax_condition = tax_condition
        self.price_list_id = price_list_id


@dataclass
class SaleOrderLine:
    """Renglón de Pedido de Venta o línea promocional editable/eliminable (RN-01, #62)."""

    product_id: UUID | None
    quantity: int
    unit_price: Decimal
    discount_percent: Decimal = Decimal("0.00")
    unit_cost_snapshot: Decimal = Decimal("0.00")
    vat_rate: Decimal = Decimal("21.00")
    description: str | None = None
    is_promo_line: bool = False
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        if self.quantity <= 0:
            raise BusinessRuleViolationError(
                "La cantidad de cada renglón debe ser mayor a cero."
            )
        self.unit_price = quantize_money(Decimal(self.unit_price))
        self.is_promo_line = bool(self.is_promo_line)
        clean_desc = (
            self.description.strip()[:180]
            if self.description and self.description.strip()
            else None
        )

        if self.is_promo_line:
            if not clean_desc or len(clean_desc) < 2:
                raise BusinessRuleViolationError(
                    "La línea de promoción debe indicar una descripción."
                )
            self.description = clean_desc
            self.discount_percent = Decimal("0.00")
            self.unit_cost_snapshot = Decimal("0.00")
        else:
            if self.product_id is None:
                raise BusinessRuleViolationError(
                    "Cada renglón de producto debe tener un producto seleccionado."
                )
            if self.unit_price < Decimal("0.00"):
                raise BusinessRuleViolationError("El precio de venta no puede ser negativo.")
            self.description = clean_desc
            self.discount_percent = validate_discount_percent(
                self.discount_percent, "descuento de línea"
            )
            self.unit_cost_snapshot = quantize_money(Decimal(self.unit_cost_snapshot))
            if self.unit_cost_snapshot < Decimal("0.00"):
                raise BusinessRuleViolationError("El costo histórico no puede ser negativo.")
        self.vat_rate = validate_vat_rate(self.vat_rate)

    @property
    def line_total(self) -> Decimal:
        if self.is_promo_line:
            return quantize_money(self.unit_price * Decimal(self.quantity))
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
    invoice_type: ArgentineInvoiceType = ArgentineInvoiceType.COMPROBANTE_X
    fiscal_voucher_number: int | None = None
    cae: str | None = None
    cae_due_date: date | None = None
    global_discount_percent: Decimal = Decimal("0.00")
    global_discount_amount: Decimal = Decimal("0.00")
    delivery_status: OrderDeliveryStatus = OrderDeliveryStatus.DRAFT
    paid_amount: Decimal = Decimal("0.00")
    notes: str | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    delivered_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.lines or not any(not line.is_promo_line for line in self.lines):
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
        if self.total_amount < Decimal("0.00"):
            raise BusinessRuleViolationError(
                "El descuento o promoción no puede superar el subtotal del pedido de venta."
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

    def update_details(
        self,
        *,
        customer_id: UUID,
        lines: list[SaleOrderLine],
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
                "No se puede editar un pedido de venta en estado Entregado o Cancelado."
            )
        if self.cae:
            raise BusinessRuleViolationError(
                "No se puede editar un pedido de venta que ya tiene CAE autorizado en ARCA."
            )
        if not lines:
            raise BusinessRuleViolationError(
                "Un pedido de venta debe contener al menos un producto."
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
                "El descuento global no puede superar el subtotal del pedido de venta."
            )
        new_total = quantize_money(new_subtotal - new_discount)
        if self.paid_amount > new_total:
            raise BusinessRuleViolationError(
                f"El nuevo total (${new_total}) no puede ser menor al monto ya cobrado "
                f"(${self.paid_amount})."
            )

        self.customer_id = customer_id
        self.lines = lines
        self.invoice_type = invoice_type
        self.global_discount_percent = clean_pct
        self.global_discount_amount = clean_fixed
        self.notes = notes.strip() or None if notes is not None else None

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

    def record_arca_authorization(
        self,
        cae: str,
        cae_due_date: date,
        fiscal_voucher_number: int,
    ) -> None:
        if self.delivery_status == OrderDeliveryStatus.CANCELLED:
            raise BusinessRuleViolationError(
                "No se puede autorizar ante ARCA un pedido cancelado."
            )
        if self.invoice_type == ArgentineInvoiceType.COMPROBANTE_X:
            raise BusinessRuleViolationError(
                "Un Comprobante X interno no se autoriza ante ARCA. Activá Datos Fiscales para emitir Factura A, B o C."  # noqa: E501
            )
        if self.cae:
            raise BusinessRuleViolationError(
                f"El pedido {self.order_number} ya cuenta con CAE autorizado ({self.cae})."
            )
        clean_cae = cae.strip()
        if not clean_cae or fiscal_voucher_number <= 0:
            raise BusinessRuleViolationError(
                "Datos de autorización CAE inválidos devueltos por el servicio."
            )
        self.cae = clean_cae
        self.cae_due_date = cae_due_date
        self.fiscal_voucher_number = fiscal_voucher_number
