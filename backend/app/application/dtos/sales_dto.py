"""DTOs de entrada y salida para Clientes (Kioscos) y Pedidos de Venta (HU-04, HU-05)."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.entities.fiscal import FiscalProfile, build_arca_qr_url
from app.domain.entities.sales import Customer, SaleOrder, SaleOrderLine
from app.domain.enums import (
    ArgentineInvoiceType,
    OrderDeliveryStatus,
    PaymentStatus,
    TaxCondition,
)


class CreateCustomerDto(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    city: str | None = Field(default=None, max_length=100)
    address: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=60)
    email: str | None = Field(default=None, max_length=255)
    tax_id: str | None = Field(default=None, max_length=20)
    tax_condition: TaxCondition | None = None
    price_list_id: UUID | None = None


class UpdateCustomerDto(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    city: str | None = Field(default=None, max_length=100)
    address: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=60)
    email: str | None = Field(default=None, max_length=255)
    tax_id: str | None = Field(default=None, max_length=20)
    tax_condition: TaxCondition | None = None
    price_list_id: UUID | None = None


class CustomerResponseDto(BaseModel):
    id: UUID
    name: str
    city: str | None = None
    address: str | None
    phone: str | None
    email: str | None
    tax_id: str | None
    tax_condition: TaxCondition | None
    price_list_id: UUID | None = None
    price_list_name: str | None = None
    pending_balance: Decimal
    created_at: datetime

    @classmethod
    def from_entity(
        cls,
        customer: Customer,
        pending_balance: Decimal = Decimal("0.00"),
        price_list_name: str | None = None,
    ) -> "CustomerResponseDto":
        return cls(
            id=customer.id,
            name=customer.name,
            city=customer.city,
            address=customer.address,
            phone=customer.phone,
            email=customer.email,
            tax_id=customer.tax_id,
            tax_condition=customer.tax_condition,
            price_list_id=customer.price_list_id,
            price_list_name=price_list_name,
            pending_balance=pending_balance,
            created_at=customer.created_at,
        )


class ImportPartiesFileDto(BaseModel):
    filename: str = Field(min_length=3, max_length=200)
    content_base64: str = Field(min_length=1)
    update_existing: bool = True


class ImportPartiesResultDto(BaseModel):
    created_count: int
    updated_count: int
    skipped_count: int
    warnings: list[str]


class CreateSaleOrderLineDto(BaseModel):
    product_id: UUID | None = None
    quantity: int = Field(default=1, gt=0)
    unit_price: Decimal
    discount_percent: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), le=Decimal("100"))
    description: str | None = Field(default=None, max_length=180)
    is_promo_line: bool = False


class CreateSaleOrderDto(BaseModel):
    customer_id: UUID
    lines: list[CreateSaleOrderLineDto] = Field(min_length=1)
    initial_status: OrderDeliveryStatus = OrderDeliveryStatus.DRAFT
    force_comprobante_x: bool = False
    global_discount_percent: Decimal = Field(
        default=Decimal("0"), ge=Decimal("0"), le=Decimal("100")
    )
    global_discount_amount: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    notes: str | None = Field(default=None, max_length=255)


class UpdateSaleOrderDto(BaseModel):
    customer_id: UUID
    lines: list[CreateSaleOrderLineDto] = Field(min_length=1)
    force_comprobante_x: bool = False
    global_discount_percent: Decimal = Field(
        default=Decimal("0"), ge=Decimal("0"), le=Decimal("100")
    )
    global_discount_amount: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    notes: str | None = Field(default=None, max_length=255)


class BatchSaleOrderIdsDto(BaseModel):
    order_ids: list[UUID] = Field(min_length=1)


class BatchSalePaymentDto(BaseModel):
    order_ids: list[UUID] = Field(min_length=1)
    cash_account_id: UUID
    description: str | None = Field(default=None, max_length=255)


class RegisterSalePaymentDto(BaseModel):
    cash_account_id: UUID
    amount: Decimal = Field(gt=Decimal("0"))
    description: str | None = Field(default=None, max_length=255)


class SaleOrderLineResponseDto(BaseModel):
    id: UUID
    product_id: UUID | None
    product_code: str
    product_name: str
    description: str | None = None
    is_promo_line: bool = False
    quantity: int
    unit_price: Decimal
    discount_percent: Decimal
    unit_cost_snapshot: Decimal
    vat_rate: Decimal
    line_total: Decimal

    @classmethod
    def from_entity(
        cls,
        line: SaleOrderLine,
        product_code: str,
        product_name: str,
    ) -> "SaleOrderLineResponseDto":
        resolved_code = "PROMO" if line.is_promo_line else product_code
        resolved_name = (
            line.description
            if (line.is_promo_line and line.description)
            else (line.description or product_name)
        )
        return cls(
            id=line.id,
            product_id=line.product_id,
            product_code=resolved_code,
            product_name=resolved_name,
            description=line.description,
            is_promo_line=line.is_promo_line,
            quantity=line.quantity,
            unit_price=line.unit_price,
            discount_percent=line.discount_percent,
            unit_cost_snapshot=line.unit_cost_snapshot,
            vat_rate=line.vat_rate,
            line_total=line.line_total,
        )


class SaleOrderResponseDto(BaseModel):
    id: UUID
    order_number: str
    invoice_type: ArgentineInvoiceType
    fiscal_voucher_number: int | None = None
    cae: str | None = None
    cae_due_date: date | None = None
    arca_qr_url: str | None = None
    customer_id: UUID
    customer_name: str
    customer_tax_id: str | None = None
    customer_tax_condition: TaxCondition | None = None
    delivery_status: OrderDeliveryStatus
    payment_status: PaymentStatus
    subtotal_amount: Decimal
    global_discount_percent: Decimal
    global_discount_amount: Decimal
    discount_amount: Decimal
    net_amount: Decimal
    vat_amount: Decimal
    total_amount: Decimal
    margin_percent: Decimal = Decimal("0.00")
    paid_amount: Decimal
    remaining_amount: Decimal
    notes: str | None
    created_by_id: UUID
    created_at: datetime
    delivered_at: datetime | None
    lines: list[SaleOrderLineResponseDto]

    @classmethod
    def from_entity(
        cls,
        order: SaleOrder,
        customer_name: str,
        products_info: dict[UUID, tuple[str, str]],
        customer_tax_id: str | None = None,
        customer_tax_condition: TaxCondition | None = None,
        fiscal_profile: FiscalProfile | None = None,
    ) -> "SaleOrderResponseDto":
        line_dtos = [
            SaleOrderLineResponseDto.from_entity(
                line,
                product_code=(
                    products_info.get(line.product_id, ("?", "Producto"))[0]
                    if line.product_id is not None
                    else "PROMO"
                ),
                product_name=(
                    products_info.get(line.product_id, ("?", "Producto"))[1]
                    if line.product_id is not None
                    else (line.description or "Promoción")
                ),
            )
            for line in order.lines
        ]
        sale_margin_pct = (
            Decimal(
                round(
                    (
                        (order.total_amount - order.total_cost_snapshot)
                        / order.total_amount
                    )
                    * Decimal("100"),
                    2,
                )
            )
            if order.total_amount > Decimal("0.00")
            else Decimal("0.00")
        )
        qr_url = (
            build_arca_qr_url(
                issue_date=order.created_at.date(),
                issuer_cuit=fiscal_profile.cuit,
                point_of_sale=fiscal_profile.point_of_sale,
                invoice_type=order.invoice_type,
                fiscal_voucher_number=order.fiscal_voucher_number,
                total_amount=order.total_amount,
                customer_tax_id=customer_tax_id,
                cae=order.cae,
            )
            if fiscal_profile is not None
            else None
        )
        return cls(
            id=order.id,
            order_number=order.order_number,
            invoice_type=order.invoice_type,
            fiscal_voucher_number=order.fiscal_voucher_number,
            cae=order.cae,
            cae_due_date=order.cae_due_date,
            arca_qr_url=qr_url,
            customer_id=order.customer_id,
            customer_name=customer_name,
            customer_tax_id=customer_tax_id,
            customer_tax_condition=customer_tax_condition,
            delivery_status=order.delivery_status,
            payment_status=order.payment_status,
            subtotal_amount=order.subtotal_amount,
            global_discount_percent=order.global_discount_percent,
            global_discount_amount=order.global_discount_amount,
            discount_amount=order.discount_amount,
            net_amount=order.net_amount,
            vat_amount=order.vat_amount,
            total_amount=order.total_amount,
            margin_percent=sale_margin_pct,
            paid_amount=order.paid_amount,
            remaining_amount=order.remaining_amount,
            notes=order.notes,
            created_by_id=order.created_by_id,
            created_at=order.created_at,
            delivered_at=order.delivered_at,
            lines=line_dtos,
        )


class BatchSaleOperationResultDto(BaseModel):
    processed_count: int
    orders: list[SaleOrderResponseDto]


class BatchDeleteOrdersResultDto(BaseModel):
    deleted_count: int
    skipped: list[str]
