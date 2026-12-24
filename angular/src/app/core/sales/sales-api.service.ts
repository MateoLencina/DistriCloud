import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import { OrderDeliveryStatus } from '../purchases/purchases.models';
import {
  CreateCustomerRequest,
  CreateSaleOrderRequest,
  Customer,
  RegisterSalePaymentRequest,
  SaleOrder,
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

  listOrders(filters?: {
    customerId?: string;
    deliveryStatus?: OrderDeliveryStatus;
  }): Observable<SaleOrder[]> {
    let params = new HttpParams();
    if (filters?.customerId) {
      params = params.set('customer_id', filters.customerId);
    }
    if (filters?.deliveryStatus) {
      params = params.set('delivery_status', filters.deliveryStatus);
    }
    return this.http.get<SaleOrder[]>(`${this.baseUrl}/sale-orders`, { params });
  }

  createOrder(payload: CreateSaleOrderRequest): Observable<SaleOrder> {
    return this.http.post<SaleOrder>(`${this.baseUrl}/sale-orders`, payload);
  }

  deliverOrder(orderId: string): Observable<SaleOrder> {
    return this.http.post<SaleOrder>(`${this.baseUrl}/sale-orders/${orderId}/deliver`, {});
  }

  cancelOrder(orderId: string): Observable<SaleOrder> {
    return this.http.post<SaleOrder>(`${this.baseUrl}/sale-orders/${orderId}/cancel`, {});
  }

  registerPayment(orderId: string, payload: RegisterSalePaymentRequest): Observable<SaleOrder> {
    return this.http.post<SaleOrder>(`${this.baseUrl}/sale-orders/${orderId}/payments`, payload);
  }
}
