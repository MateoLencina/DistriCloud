"""DTOs de entrada y salida para Logística: Picking, Hoja de Ruta e Inventario Físico (#58)."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.enums import OrderDeliveryStatus, PaymentStatus


class BuildLogisticsSheetRequestDto(BaseModel):
    """Solicitud con los IDs de Pedidos de Venta a consolidar en Picking u Hoja de Ruta."""

    sale_order_ids: list[UUID] = Field(min_length=1)


class PickingOrderAllocationDto(BaseModel):
    """Desglose de cuántas unidades de un producto corresponden a cada pedido."""

    order_id: UUID
    order_number: str
    customer_name: str
    quantity: int
    delivery_status: OrderDeliveryStatus


class PickingSheetItemDto(BaseModel):
    """Renglón consolidado de producto para preparación en depósito."""

    product_id: UUID
    product_code: str
    product_name: str
    category_name: str
    total_quantity: int
    pending_deduction_quantity: int
    current_stock: int
    projected_remaining_stock: int
    has_stock_shortage: bool
    shortage_quantity: int
    allocations: list[PickingOrderAllocationDto]


class PickingSheetResponseDto(BaseModel):
    """Planilla consolidada de preparación de mercadería (Picking por lote)."""

    generated_at: datetime
    orders_count: int
    distinct_products_count: int
    total_units: int
    shortage_products_count: int
    order_numbers: list[str]
    items: list[PickingSheetItemDto]


class RouteStopItemPreviewDto(BaseModel):
    """Resumen compacto de ítems dentro de una parada de reparto."""

    product_code: str
    product_name: str
    quantity: int


class RouteStopDto(BaseModel):
    """Parada individual de entrega correspondiente a un Pedido de Venta."""

    order_id: UUID
    order_number: str
    created_at: datetime
    delivery_status: OrderDeliveryStatus
    payment_status: PaymentStatus
    customer_id: UUID
    customer_name: str
    city: str
    address: str | None
    phone: str | None
    notes: str | None
    lines_count: int
    total_units: int
    order_total: Decimal
    paid_amount: Decimal
    amount_to_collect: Decimal
    customer_previous_balance: Decimal
    customer_total_account_balance: Decimal
    lines_preview: list[RouteStopItemPreviewDto]


class RouteCityGroupDto(BaseModel):
    """Agrupación geográfica de paradas de reparto por Ciudad / Localidad."""

    city: str
    stops_count: int
    total_units: int
    total_order_amount: Decimal
    total_to_collect: Decimal
    stops: list[RouteStopDto]


class RouteSheetResponseDto(BaseModel):
    """Hoja de Ruta de Reparto agrupada por ciudad con saldos a cobrar."""

    generated_at: datetime
    orders_count: int
    cities_count: int
    total_units: int
    total_order_amount: Decimal
    total_to_collect: Decimal
    undelivered_order_ids: list[UUID]
    city_groups: list[RouteCityGroupDto]


class PhysicalInventoryItemInputDto(BaseModel):
    """Conteo físico relevado en estantería para un producto."""

    product_id: UUID
    counted_stock: int = Field(ge=-1_000_000, le=1_000_000)


class ApplyPhysicalInventoryRequestDto(BaseModel):
    """Solicitud de ajuste masivo de inventario físico al estilo stock.quant de Odoo."""

    items: list[PhysicalInventoryItemInputDto] = Field(min_length=1)
    notes: str | None = Field(default=None, max_length=240)


class PhysicalInventoryAppliedItemDto(BaseModel):
    """Detalle individual de un producto ajustado durante el recuento físico."""

    product_id: UUID
    product_code: str
    product_name: str
    previous_stock: int
    counted_stock: int
    quantity_delta: int
    unit_cost: Decimal
    valuation_impact: Decimal


class ApplyPhysicalInventoryResponseDto(BaseModel):
    """Resultado consolidado del recuento físico masivo aplicado."""

    applied_at: datetime
    submitted_count: int
    adjusted_count: int
    unchanged_count: int
    net_units_delta: int
    net_valuation_impact: Decimal
    notes: str
    adjustments: list[PhysicalInventoryAppliedItemDto]
