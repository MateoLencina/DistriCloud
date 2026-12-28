import { CurrencyPipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { ReportsApiService } from '../../core/reports/reports-api.service';
import {
  CashAccountBalanceItem,
  CustomerDebtItem,
  CustomerRankingItem,
  ExpenseByCategoryItem,
  ManagementReport,
  ProductRankingItem,
  ProfitSummary,
  StockAlertItem,
  StockValuationSummary,
  SupplierDebtItem,
} from '../../core/reports/reports.models';
import { compareNumber, compareText, createTableSorter } from '../../shared/table-sort';

@Component({
  selector: 'app-reports',
  imports: [FormsModule, CurrencyPipe, RouterLink],
  templateUrl: './reports.component.html',
  styleUrl: './reports.component.css',
})
export class ReportsComponent implements OnInit {
  private readonly reportsApi = inject(ReportsApiService);

  readonly report = signal<ManagementReport | null>(null);
  readonly isLoading = signal(false);
  readonly errorMessage = signal<string | null>(null);

  startDate = '';
  endDate = '';

  readonly expensesSorter = createTableSorter<ExpenseByCategoryItem, 'category_name' | 'total_amount'>(
    {
      category_name: (a, b, f) => compareText(a.category_name, b.category_name) * f,
      total_amount: (a, b, f) => compareNumber(a.total_amount, b.total_amount) * f,
    },
  );
  readonly sortedExpenses = computed(() =>
    this.expensesSorter.sort(this.report()?.profit.expenses_by_category ?? []),
  );

  readonly debtorSorter = createTableSorter<
    CustomerDebtItem,
    'customer_name' | 'pending_orders_count' | 'pending_balance'
  >({
    customer_name: (a, b, f) => compareText(a.customer_name, b.customer_name) * f,
    pending_orders_count: (a, b, f) =>
      compareNumber(a.pending_orders_count, b.pending_orders_count) * f,
    pending_balance: (a, b, f) => compareNumber(a.pending_balance, b.pending_balance) * f,
  });
  readonly sortedDebtors = computed(() =>
    this.debtorSorter.sort(this.report()?.credit_balances.debtor_customers ?? []),
  );

  readonly creditorSorter = createTableSorter<
    SupplierDebtItem,
    'supplier_name' | 'pending_orders_count' | 'pending_balance'
  >({
    supplier_name: (a, b, f) => compareText(a.supplier_name, b.supplier_name) * f,
    pending_orders_count: (a, b, f) =>
      compareNumber(a.pending_orders_count, b.pending_orders_count) * f,
    pending_balance: (a, b, f) => compareNumber(a.pending_balance, b.pending_balance) * f,
  });
  readonly sortedCreditors = computed(() =>
    this.creditorSorter.sort(this.report()?.credit_balances.creditor_suppliers ?? []),
  );

  readonly cashAccSorter = createTableSorter<CashAccountBalanceItem, 'name' | 'current_balance'>({
    name: (a, b, f) => compareText(a.name, b.name) * f,
    current_balance: (a, b, f) => compareNumber(a.current_balance, b.current_balance) * f,
  });
  readonly sortedCashAccounts = computed(() =>
    this.cashAccSorter.sort(this.report()?.cash_flow.accounts ?? []),
  );

  readonly stockAlertSorter = createTableSorter<
    StockAlertItem,
    'code' | 'name' | 'current_stock' | 'alert_type'
  >({
    code: (a, b, f) => compareText(a.code, b.code) * f,
    name: (a, b, f) => compareText(a.name, b.name) * f,
    current_stock: (a, b, f) => compareNumber(a.current_stock, b.current_stock) * f,
    alert_type: (a, b, f) => compareText(a.alert_type, b.alert_type) * f,
  });
  readonly sortedStockAlerts = computed(() =>
    this.stockAlertSorter.sort(this.report()?.stock_valuation.attention_products ?? []),
  );

  readonly topProductsSorter = createTableSorter<
    ProductRankingItem,
    | 'product_name'
    | 'units_sold'
    | 'net_revenue'
    | 'estimated_gross_profit'
    | 'profit_margin_percent'
  >({
    product_name: (a, b, f) =>
      compareText(`${a.product_code} ${a.product_name}`, `${b.product_code} ${b.product_name}`) * f,
    units_sold: (a, b, f) => compareNumber(a.units_sold, b.units_sold) * f,
    net_revenue: (a, b, f) => compareNumber(a.net_revenue, b.net_revenue) * f,
    estimated_gross_profit: (a, b, f) =>
      compareNumber(a.estimated_gross_profit, b.estimated_gross_profit) * f,
    profit_margin_percent: (a, b, f) =>
      compareNumber(this.productMarginPct(a), this.productMarginPct(b)) * f,
  });
  readonly sortedTopProducts = computed(() =>
    this.topProductsSorter.sort(this.report()?.rankings.top_products ?? []),
  );

  readonly topCustomersSorter = createTableSorter<
    CustomerRankingItem,
    'customer_name' | 'delivered_orders_count' | 'total_purchased'
  >({
    customer_name: (a, b, f) => compareText(a.customer_name, b.customer_name) * f,
    delivered_orders_count: (a, b, f) =>
      compareNumber(a.delivered_orders_count, b.delivered_orders_count) * f,
    total_purchased: (a, b, f) => compareNumber(a.total_purchased, b.total_purchased) * f,
  });
  readonly sortedTopCustomers = computed(() =>
    this.topCustomersSorter.sort(this.report()?.rankings.top_customers ?? []),
  );

  ngOnInit(): void {
    this.loadReport();
  }

  loadReport(): void {
    this.isLoading.set(true);
    this.errorMessage.set(null);
    this.reportsApi
      .getManagementReport({
        startDate: this.startDate || undefined,
        endDate: this.endDate || undefined,
      })
      .subscribe({
        next: (data) => {
          this.report.set(data);
          this.isLoading.set(false);
        },
        error: (err: unknown) => {
          this.isLoading.set(false);
          const msg =
            err instanceof HttpErrorResponse && err.error?.detail
              ? String(err.error.detail)
              : 'No se pudieron cargar los informes gerenciales.';
          this.errorMessage.set(msg);
        },
      });
  }

  applyCurrentMonth(): void {
    const now = new Date();
    const year = now.getFullYear();
    const month = String(now.getMonth() + 1).padStart(2, '0');
    const lastDay = new Date(year, now.getMonth() + 1, 0).getDate();
    this.startDate = `${year}-${month}-01`;
    this.endDate = `${year}-${month}-${String(lastDay).padStart(2, '0')}`;
    this.loadReport();
  }

  clearDates(): void {
    this.startDate = '';
    this.endDate = '';
    this.loadReport();
  }

  isNegative(value: string | number): boolean {
    return Number(value) < 0;
  }

  grossMarkupPct(p: ProfitSummary): string {
    if (p.gross_markup_percent !== undefined) {
      return this.formatPct(Number(p.gross_markup_percent));
    }
    const cogs = Number(p.cost_of_goods_sold);
    return cogs > 0 ? this.formatPct((Number(p.gross_profit) / cogs) * 100) : '0';
  }

  grossMarginPct(p: ProfitSummary): string {
    if (p.gross_margin_percent !== undefined) {
      return this.formatPct(Number(p.gross_margin_percent));
    }
    const rev = Number(p.delivered_sales_revenue);
    return rev > 0 ? this.formatPct((Number(p.gross_profit) / rev) * 100) : '0';
  }

  netProfitPct(p: ProfitSummary): string {
    if (p.net_profit_percent !== undefined) {
      return this.formatPct(Number(p.net_profit_percent));
    }
    const rev = Number(p.delivered_sales_revenue);
    return rev > 0 ? this.formatPct((Number(p.net_profit) / rev) * 100) : '0';
  }

  stockMarginPct(s: StockValuationSummary): string {
    if (s.potential_margin_percent !== undefined) {
      return this.formatPct(Number(s.potential_margin_percent));
    }
    const cost = Number(s.valuation_at_cost);
    return cost > 0 ? this.formatPct((Number(s.potential_gross_profit) / cost) * 100) : '0';
  }

  productMarginPct(item: ProductRankingItem): number {
    if (item.profit_margin_percent !== undefined) {
      return Number(item.profit_margin_percent);
    }
    const rev = Number(item.net_revenue);
    const prof = Number(item.estimated_gross_profit);
    const cost = rev - prof;
    return cost > 0 ? Math.round(((prof / cost) * 100 + Number.EPSILON) * 10) / 10 : 0;
  }

  formatPct(val: number): string {
    const rounded = Math.round((val + Number.EPSILON) * 10) / 10;
    return Number.isInteger(rounded) ? `${rounded}` : rounded.toFixed(1);
  }
}
