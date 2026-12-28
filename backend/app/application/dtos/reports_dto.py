"""DTOs para los 5 Informes Gerenciales de DistriCloud (HU-07, RF-14 a RF-18)."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from app.domain.enums import CashAccountType


class ExpenseByCategoryDto(BaseModel):
    category_name: str
    total_amount: Decimal


class ProfitSummaryDto(BaseModel):
    """RF-15: Ganancia Neta Real = Ventas Entregadas - Costo Histórico - Gastos Operativos."""

    delivered_orders_count: int
    delivered_sales_revenue: Decimal
    cost_of_goods_sold: Decimal
    gross_profit: Decimal
    gross_markup_percent: Decimal = Decimal("0.00")
    gross_margin_percent: Decimal = Decimal("0.00")
    operating_expenses: Decimal
    net_profit: Decimal
    net_profit_percent: Decimal = Decimal("0.00")
    expenses_by_category: list[ExpenseByCategoryDto]


class CustomerDebtItemDto(BaseModel):
    customer_id: UUID
    customer_name: str
    pending_orders_count: int
    pending_balance: Decimal


class SupplierDebtItemDto(BaseModel):
    supplier_id: UUID
    supplier_name: str
    pending_orders_count: int
    pending_balance: Decimal


class AccountsBalanceSummaryDto(BaseModel):
    """RF-14: Estado consolidado de Cuentas Corrientes de Clientes y Deuda a Proveedores."""

    total_receivable_from_customers: Decimal
    total_payable_to_suppliers: Decimal
    net_credit_position: Decimal
    debtor_customers: list[CustomerDebtItemDto]
    creditor_suppliers: list[SupplierDebtItemDto]


class CashAccountBalanceDto(BaseModel):
    account_id: UUID
    name: str
    account_type: CashAccountType
    current_balance: Decimal


class CashFlowSummaryDto(BaseModel):
    """RF-16: Saldos actuales por cuenta y flujo real del período (sin transferencias internas)."""

    total_cash_balance: Decimal
    period_inflows: Decimal
    period_outflows: Decimal
    net_cash_flow: Decimal
    accounts: list[CashAccountBalanceDto]


class StockAlertItemDto(BaseModel):
    product_id: UUID
    code: str
    name: str
    current_stock: int
    alert_type: str


class StockValuationDto(BaseModel):
    """RF-17: Capital invertido en mercadería física y alertas de faltantes / recuento."""

    total_positive_units: int
    valuation_at_cost: Decimal
    valuation_at_sale_price: Decimal
    potential_gross_profit: Decimal
    potential_margin_percent: Decimal = Decimal("0.00")
    attention_products: list[StockAlertItemDto]


class ProductRankingItemDto(BaseModel):
    product_id: UUID
    product_code: str
    product_name: str
    units_sold: int
    net_revenue: Decimal
    estimated_gross_profit: Decimal
    profit_margin_percent: Decimal = Decimal("0.00")


class CustomerRankingItemDto(BaseModel):
    customer_id: UUID
    customer_name: str
    delivered_orders_count: int
    total_purchased: Decimal


class RankingsSummaryDto(BaseModel):
    """RF-18: Rankings comerciales de productos y mejores clientes en el período."""

    top_products: list[ProductRankingItemDto]
    top_customers: list[CustomerRankingItemDto]


class ManagementReportDto(BaseModel):
    """Reporte gerencial integral filtrable por rango de fechas."""

    start_date: date | None
    end_date: date | None
    profit: ProfitSummaryDto
    credit_balances: AccountsBalanceSummaryDto
    cash_flow: CashFlowSummaryDto
    stock_valuation: StockValuationDto
    rankings: RankingsSummaryDto
