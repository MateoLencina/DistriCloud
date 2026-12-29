import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  BatchDeleteOrdersResult,
  BatchSaleOperationResult,
  CreateCustomerRequest,
  CreateSaleOrderRequest,
  Customer,
  ImportPartiesRequest,
  ImportPartiesResult,
  RegisterSalePaymentRequest,
  SaleOrder,
  SaleOrderFilters,
  UpdateSaleOrderRequest,
} from './sales.models';

@Injectable({ providedIn: 'root' })
export class SalesApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = environment.apiBaseUrl;

  listCustomers(): Observable<Customer[]> {
    return this.http.get<Customer[]>(`${this.baseUrl}/customers`);
  }

  createCustomer(payload: CreateCustomerRequest): Observable<Customer> {
    return this.http.post<Customer>(`${this.baseUrl}/customers`, payload);
  }

  updateCustomer(customerId: string, payload: CreateCustomerRequest): Observable<Customer> {
    return this.http.put<Customer>(`${this.baseUrl}/customers/${customerId}`, payload);
  }

  deleteCustomer(customerId: string): Observable<void> {
    return this.http.delete<void>(`${this.baseUrl}/customers/${customerId}`);
  }

  exportCustomers(format: 'xlsx' | 'csv'): Observable<Blob> {
    const params = new HttpParams().set('format', format);
    return this.http.get(`${this.baseUrl}/customers/export`, {
      params,
      responseType: 'blob',
    });
  }

  importCustomers(payload: ImportPartiesRequest): Observable<ImportPartiesResult> {
    return this.http.post<ImportPartiesResult>(`${this.baseUrl}/customers/import`, payload);
  }

  listOrders(filters?: SaleOrderFilters): Observable<SaleOrder[]> {
    let params = new HttpParams();
    if (filters?.customerId) {
      params = params.set('customer_id', filters.customerId);
    }
    if (filters?.deliveryStatus) {
      params = params.set('delivery_status', filters.deliveryStatus);
    }
    if (filters?.excludeCancelled) {
      params = params.set('exclude_cancelled', 'true');
    }
    if (filters?.paymentStatus) {
      params = params.set('payment_status', filters.paymentStatus);
    }
    if (filters?.startDate) {
      params = params.set('start_date', filters.startDate);
    }
    if (filters?.endDate) {
      params = params.set('end_date', filters.endDate);
    }
    if (filters?.search?.trim()) {
      params = params.set('search', filters.search.trim());
    }
    return this.http.get<SaleOrder[]>(`${this.baseUrl}/sale-orders`, { params });
  }

  createOrder(payload: CreateSaleOrderRequest): Observable<SaleOrder> {
    return this.http.post<SaleOrder>(`${this.baseUrl}/sale-orders`, payload);
  }

  updateOrder(orderId: string, payload: UpdateSaleOrderRequest): Observable<SaleOrder> {
    return this.http.put<SaleOrder>(`${this.baseUrl}/sale-orders/${orderId}`, payload);
  }

  confirmOrder(orderId: string): Observable<SaleOrder> {
    return this.http.post<SaleOrder>(`${this.baseUrl}/sale-orders/${orderId}/confirm`, {});
  }

  deliverOrder(orderId: string): Observable<SaleOrder> {
    return this.http.post<SaleOrder>(`${this.baseUrl}/sale-orders/${orderId}/deliver`, {});
  }

  cancelOrder(orderId: string): Observable<SaleOrder> {
    return this.http.post<SaleOrder>(`${this.baseUrl}/sale-orders/${orderId}/cancel`, {});
  }

  deleteOrder(orderId: string): Observable<void> {
    return this.http.delete<void>(`${this.baseUrl}/sale-orders/${orderId}`);
  }

  batchDeleteOrders(orderIds: string[]): Observable<BatchDeleteOrdersResult> {
    return this.http.post<BatchDeleteOrdersResult>(
      `${this.baseUrl}/sale-orders/batch/delete`,
      { order_ids: orderIds },
    );
  }

  registerPayment(orderId: string, payload: RegisterSalePaymentRequest): Observable<SaleOrder> {
    return this.http.post<SaleOrder>(`${this.baseUrl}/sale-orders/${orderId}/payments`, payload);
  }

  authorizeOrderInArca(orderId: string): Observable<SaleOrder> {
    return this.http.post<SaleOrder>(`${this.baseUrl}/sale-orders/${orderId}/authorize-arca`, {});
  }

  batchConfirmOrders(orderIds: string[]): Observable<BatchSaleOperationResult> {
    return this.http.post<BatchSaleOperationResult>(
      `${this.baseUrl}/sale-orders/batch/confirm`,
      { order_ids: orderIds },
    );
  }

  batchDeliverOrders(orderIds: string[]): Observable<BatchSaleOperationResult> {
    return this.http.post<BatchSaleOperationResult>(
      `${this.baseUrl}/sale-orders/batch/deliver`,
      { order_ids: orderIds },
    );
  }

  batchPayOrders(
    orderIds: string[],
    cashAccountId: string,
    description?: string | null,
  ): Observable<BatchSaleOperationResult> {
    return this.http.post<BatchSaleOperationResult>(
      `${this.baseUrl}/sale-orders/batch/payments`,
      {
        order_ids: orderIds,
        cash_account_id: cashAccountId,
        description: description ?? null,
      },
    );
  }
}
