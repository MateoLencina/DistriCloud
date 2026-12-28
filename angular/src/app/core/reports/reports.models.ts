import { CashAccountType } from '../cash/cash.models';

export interface ExpenseByCategoryItem {
  category_name: string;
  total_amount: string;
}

export interface ProfitSummary {
  delivered_orders_count: number;
  delivered_sales_revenue: string;
  cost_of_goods_sold: string;
  gross_profit: string;
  gross_markup_percent?: string;
  gross_margin_percent?: string;
  operating_expenses: string;
  net_profit: string;
  net_profit_percent?: string;
  expenses_by_category: ExpenseByCategoryItem[];
}

export interface CustomerDebtItem {
  customer_id: string;
  customer_name: string;
  pending_orders_count: number;
  pending_balance: string;
}

export interface SupplierDebtItem {
  supplier_id: string;
  supplier_name: string;
  pending_orders_count: number;
  pending_balance: string;
}

export interface AccountsBalanceSummary {
  total_receivable_from_customers: string;
  total_payable_to_suppliers: string;
  net_credit_position: string;
  debtor_customers: CustomerDebtItem[];
  creditor_suppliers: SupplierDebtItem[];
}

export interface CashAccountBalanceItem {
  account_id: string;
  name: string;
  account_type: CashAccountType;
  current_balance: string;
}

export interface CashFlowSummary {
  total_cash_balance: string;
  period_inflows: string;
  period_outflows: string;
  net_cash_flow: string;
  accounts: CashAccountBalanceItem[];
}

export interface StockAlertItem {
  product_id: string;
  code: string;
  name: string;
  current_stock: number;
  alert_type: 'NEGATIVE_RECOUNT' | 'OUT_OF_STOCK';
}

export interface StockValuationSummary {
  total_positive_units: number;
  valuation_at_cost: string;
  valuation_at_sale_price: string;
  potential_gross_profit: string;
  potential_margin_percent?: string;
  attention_products: StockAlertItem[];
}

export interface ProductRankingItem {
  product_id: string;
  product_code: string;
  product_name: string;
  units_sold: number;
  net_revenue: string;
  estimated_gross_profit: string;
  profit_margin_percent?: string;
}

export interface CustomerRankingItem {
  customer_id: string;
  customer_name: string;
  delivered_orders_count: number;
  total_purchased: string;
}

export interface RankingsSummary {
  top_products: ProductRankingItem[];
  top_customers: CustomerRankingItem[];
}

export interface ManagementReport {
  start_date: string | null;
  end_date: string | null;
  profit: ProfitSummary;
  credit_balances: AccountsBalanceSummary;
  cash_flow: CashFlowSummary;
  stock_valuation: StockValuationSummary;
  rankings: RankingsSummary;
}
