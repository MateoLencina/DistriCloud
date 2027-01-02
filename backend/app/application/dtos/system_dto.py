"""DTOs de la capa de Aplicación para estado modular y Tablero Ejecutivo en vivo (#48)."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from app.domain.enums import OrderDeliveryStatus, PaymentStatus


class ModuleSummaryDto(BaseModel):
    """Resumen navegable de un módulo funcional del ERP."""

    key: str
    name: str
    description: str
    route: str
    status: str


class SystemOverviewDto(BaseModel):
    """Vista general del estado del backend y sus módulos de negocio."""

    app_name: str
    version: str
    environment: str
    cloud_ready: bool
    modules: list[ModuleSummaryDto]


class DashboardRecentOrderDto(BaseModel):
    """Fila resumida de últimos pedidos para el Tablero Ejecutivo."""

    id: UUID
    order_number: str
    party_name: str
    delivery_status: OrderDeliveryStatus
    payment_status: PaymentStatus
    total_amount: Decimal
    remaining_amount: Decimal
    created_at: datetime


class ExecutiveDashboardDto(BaseModel):
    """Indicadores operativos, financieros y alertas en vivo estilo Odoo Enterprise (#48)."""

    company_name: str
    sales_draft_count: int
    sales_to_deliver_count: int
    sales_unpaid_count: int
    purchases_to_receive_count: int
    purchases_unpaid_count: int
    today_orders_count: int
    today_sales_total: Decimal
    month_delivered_revenue: Decimal
    month_net_profit: Decimal
    month_net_margin_percent: Decimal
    total_cash_balance: Decimal
    total_receivable: Decimal
    total_payable: Decimal
    active_products_count: int
    critical_stock_count: int
    customers_count: int
    suppliers_count: int
    active_promotions_count: int
    agenda_overdue_count: int = 0
    agenda_today_count: int = 0
    recent_sales: list[DashboardRecentOrderDto]
    recent_purchases: list[DashboardRecentOrderDto]
