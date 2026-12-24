import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  CreatePurchaseOrderRequest,
  OrderDeliveryStatus,
  PurchaseOrder,
  RegisterPurchasePaymentRequest,
  Supplier,
} from './purchases.models';

@Injectable({ providedIn: 'root' })
export class PurchasesApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = environment.apiBaseUrl;

  listSuppliers(): Observable<Supplier[]> {
    return this.http.get<Supplier[]>(`${this.baseUrl}/suppliers`);
  }

  createSupplier(name: string): Observable<Supplier> {
    return this.http.post<Supplier>(`${this.baseUrl}/suppliers`, { name });
  }

  renameSupplier(supplierId: string, name: string): Observable<Supplier> {
    return this.http.put<Supplier>(`${this.baseUrl}/suppliers/${supplierId}`, { name });
  }

  listOrders(filters?: {
    supplierId?: string;
    deliveryStatus?: OrderDeliveryStatus;
  }): Observable<PurchaseOrder[]> {
    let params = new HttpParams();
    if (filters?.supplierId) {
      params = params.set('supplier_id', filters.supplierId);
    }
    if (filters?.deliveryStatus) {
      params = params.set('delivery_status', filters.deliveryStatus);
    }
    return this.http.get<PurchaseOrder[]>(`${this.baseUrl}/purchase-orders`, { params });
  }

  createOrder(payload: CreatePurchaseOrderRequest): Observable<PurchaseOrder> {
    return this.http.post<PurchaseOrder>(`${this.baseUrl}/purchase-orders`, payload);
  }

  deliverOrder(orderId: string): Observable<PurchaseOrder> {
    return this.http.post<PurchaseOrder>(`${this.baseUrl}/purchase-orders/${orderId}/deliver`, {});
  }

  cancelOrder(orderId: string): Observable<PurchaseOrder> {
    return this.http.post<PurchaseOrder>(`${this.baseUrl}/purchase-orders/${orderId}/cancel`, {});
  }

  registerPayment(
    orderId: string,
    payload: RegisterPurchasePaymentRequest,
  ): Observable<PurchaseOrder> {
    return this.http.post<PurchaseOrder>(
      `${this.baseUrl}/purchase-orders/${orderId}/payments`,
      payload,
    );
  }
}
