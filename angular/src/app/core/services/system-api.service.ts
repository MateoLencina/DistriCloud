import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import { OrderDeliveryStatus, PaymentStatus } from '../purchases/purchases.models';

export interface ModuleSummary {
  key: string;
  name: string;
  description: string;
  route?: string;
  status: string;
}

export interface SystemOverview {
  app_name: string;
  version: string;
  environment: string;
  cloud_ready: boolean;
  modules: ModuleSummary[];
}

export interface DashboardRecentOrder {
  id: string;
  order_number: string;
  party_name: string;
  delivery_status: OrderDeliveryStatus;
  payment_status: PaymentStatus;
  total_amount: string;
  remaining_amount: string;
  created_at: string;
}

export interface ExecutiveDashboard {
  company_name: string;
  sales_draft_count: number;
  sales_to_deliver_count: number;
  sales_unpaid_count: number;
  purchases_to_receive_count: number;
  purchases_unpaid_count: number;
  today_orders_count: number;
  today_sales_total: string;
  month_delivered_revenue: string;
  month_net_profit: string;
  month_net_margin_percent: string;
  total_cash_balance: string;
  total_receivable: string;
  total_payable: string;
  active_products_count: number;
  critical_stock_count: number;
  customers_count: number;
  suppliers_count: number;
  active_promotions_count: number;
  agenda_overdue_count?: number;
  agenda_today_count?: number;
  recent_sales: DashboardRecentOrder[];
  recent_purchases: DashboardRecentOrder[];
}

@Injectable({ providedIn: 'root' })
export class SystemApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = environment.apiBaseUrl;

  getOverview(): Observable<SystemOverview> {
    return this.http.get<SystemOverview>(`${this.baseUrl}/system/overview`);
  }

  getExecutiveDashboard(): Observable<ExecutiveDashboard> {
    return this.http.get<ExecutiveDashboard>(`${this.baseUrl}/system/dashboard`);
  }
}
