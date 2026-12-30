"""DTOs de entrada y salida para Proveedores y Pedidos de Compra con descuentos (HU-02)."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.entities.purchases import PurchaseOrder, PurchaseOrderLine, Supplier
from app.domain.enums import (
    ArgentineInvoiceType,
    OrderDeliveryStatus,
    PaymentStatus,
    TaxCondition,
)


class CreateSupplierDto(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    city: str | None = Field(default=None, max_length=100)
    tax_id: str | None = Field(default=None, max_length=20)
    tax_condition: TaxCondition | None = None


class RenameSupplierDto(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    city: str | None = Field(default=None, max_length=100)
    tax_id: str | None = Field(default=None, max_length=20)
    tax_condition: TaxCondition | None = None


class SupplierResponseDto(BaseModel):
    id: UUID
    name: str
    city: str | None = None
    tax_id: str | None
    tax_condition: TaxCondition | None
    created_at: datetime

    @classmethod
    def from_entity(cls, supplier: Supplier) -> "SupplierResponseDto":
        return cls(
            id=supplier.id,
            name=supplier.name,
            city=supplier.city,
            tax_id=supplier.tax_id,
            tax_condition=supplier.tax_condition,
            created_at=supplier.created_at,
        )


class CreatePurchaseOrderLineDto(BaseModel):
    product_id: UUID
    quantity: int = Field(gt=0)
    unit_cost: Decimal = Field(ge=Decimal("0"))
    discount_percent: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), le=Decimal("100"))


CatalogCostTarget = Literal["NONE", "COST_1", "COST_2"]


class CreatePurchaseOrderDto(BaseModel):
    supplier_id: UUID
    lines: list[CreatePurchaseOrderLineDto] = Field(min_length=1)
    initial_status: OrderDeliveryStatus = OrderDeliveryStatus.DRAFT
    invoice_type: ArgentineInvoiceType = ArgentineInvoiceType.COMPROBANTE_X
    global_discount_percent: Decimal = Field(
        default=Decimal("0"), ge=Decimal("0"), le=Decimal("100")
    )
    global_discount_amount: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    notes: str | None = Field(default=None, max_length=255)
    update_product_costs: bool = True
    cost_update_target: CatalogCostTarget | None = None
    recalculate_sale_prices: bool = False

    def resolved_cost_target(self) -> CatalogCostTarget:
        if self.cost_update_target is not None:
            return self.cost_update_target
        return "COST_1" if self.update_product_costs else "NONE"


class UpdatePurchaseOrderDto(BaseModel):
    supplier_id: UUID
    lines: list[CreatePurchaseOrderLineDto] = Field(min_length=1)
    invoice_type: ArgentineInvoiceType = ArgentineInvoiceType.COMPROBANTE_X
    global_discount_percent: Decimal = Field(
        default=Decimal("0"), ge=Decimal("0"), le=Decimal("100")
    )
    global_discount_amount: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    notes: str | None = Field(default=None, max_length=255)
    update_product_costs: bool = False
    cost_update_target: CatalogCostTarget | None = None
    recalculate_sale_prices: bool = False

    def resolved_cost_target(self) -> CatalogCostTarget:
        if self.cost_update_target is not None:
            return self.cost_update_target
        return "COST_1" if self.update_product_costs else "NONE"


class BatchPurchaseOrderIdsDto(BaseModel):
    order_ids: list[UUID] = Field(min_length=1)


class BatchPurchasePaymentDto(BaseModel):
    order_ids: list[UUID] = Field(min_length=1)
    cash_account_id: UUID
    description: str | None = Field(default=None, max_length=255)


class RegisterPurchasePaymentDto(BaseModel):
    cash_account_id: UUID
    amount: Decimal = Field(gt=Decimal("0"))
    description: str | None = Field(default=None, max_length=255)


class PurchaseOrderLineResponseDto(BaseModel):
    id: UUID
    product_id: UUID
    product_code: str
    product_name: str
    quantity: int
    unit_cost: Decimal
    discount_percent: Decimal
    vat_rate: Decimal
    line_total: Decimal

    @classmethod
    def from_entity(
        cls,
        line: PurchaseOrderLine,
        product_code: str,
        product_name: str,
    ) -> "PurchaseOrderLineResponseDto":
        return cls(
            id=line.id,
            product_id=line.product_id,
            product_code=product_code,
            product_name=product_name,
            quantity=line.quantity,
            unit_cost=line.unit_cost,
            discount_percent=line.discount_percent,
            vat_rate=line.vat_rate,
            line_total=line.line_total,
        )


class PurchaseOrderResponseDto(BaseModel):
    id: UUID
    order_number: str
    invoice_type: ArgentineInvoiceType
    supplier_id: UUID
    supplier_name: str
    supplier_tax_id: str | None = None
    supplier_tax_condition: TaxCondition | None = None
    delivery_status: OrderDeliveryStatus
    payment_status: PaymentStatus
    subtotal_amount: Decimal
    global_discount_percent: Decimal
    global_discount_amount: Decimal
    discount_amount: Decimal
    net_amount: Decimal
    vat_amount: Decimal
    total_amount: Decimal
    paid_amount: Decimal
    remaining_amount: Decimal
    notes: str | None
    created_by_id: UUID
    created_at: datetime
    delivered_at: datetime | None
    lines: list[PurchaseOrderLineResponseDto]

    @classmethod
    def from_entity(
        cls,
        order: PurchaseOrder,
        supplier_name: str,
        products_info: dict[UUID, tuple[str, str]],
        supplier_tax_id: str | None = None,
        supplier_tax_condition: TaxCondition | None = None,
    ) -> "PurchaseOrderResponseDto":
        line_dtos = [
            PurchaseOrderLineResponseDto.from_entity(
                line,
                product_code=products_info.get(line.product_id, ("?", "Producto"))[0],
                product_name=products_info.get(line.product_id, ("?", "Producto"))[1],
            )
            for line in order.lines
        ]
        return cls(
            id=order.id,
            order_number=order.order_number,
            invoice_type=order.invoice_type,
            supplier_id=order.supplier_id,
            supplier_name=supplier_name,
            supplier_tax_id=supplier_tax_id,
            supplier_tax_condition=supplier_tax_condition,
            delivery_status=order.delivery_status,
            payment_status=order.payment_status,
            subtotal_amount=order.subtotal_amount,
            global_discount_percent=order.global_discount_percent,
            global_discount_amount=order.global_discount_amount,
            discount_amount=order.discount_amount,
            net_amount=order.net_amount,
            vat_amount=order.vat_amount,
            total_amount=order.total_amount,
            paid_amount=order.paid_amount,
            remaining_amount=order.remaining_amount,
            notes=order.notes,
            created_by_id=order.created_by_id,
            created_at=order.created_at,
            delivered_at=order.delivered_at,
            lines=line_dtos,
        )


class BatchPurchaseOperationResultDto(BaseModel):
    processed_count: int
    orders: list[PurchaseOrderResponseDto]


class BatchDeletePurchaseOrdersResultDto(BaseModel):
    deleted_count: int
    skipped: list[str]
