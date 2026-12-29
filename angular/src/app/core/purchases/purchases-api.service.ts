import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import { TaxCondition } from '../fiscal/fiscal.models';
import { ImportPartiesRequest, ImportPartiesResult } from '../sales/sales.models';
import {
  BatchDeletePurchaseOrdersResult,
  BatchPurchaseOperationResult,
  CreatePurchaseOrderRequest,
  PurchaseOrder,
  PurchaseOrderFilters,
  RegisterPurchasePaymentRequest,
  Supplier,
  UpdatePurchaseOrderRequest,
} from './purchases.models';

@Injectable({ providedIn: 'root' })
export class PurchasesApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = environment.apiBaseUrl;

  listSuppliers(): Observable<Supplier[]> {
    return this.http.get<Supplier[]>(`${this.baseUrl}/suppliers`);
  }

  createSupplier(
    name: string,
    taxId?: string | null,
    taxCondition?: TaxCondition | null,
    city?: string | null,
  ): Observable<Supplier> {
    const body: Record<string, unknown> = { name };
    if (city) {
      body['city'] = city;
    }
    if (taxId) {
      body['tax_id'] = taxId;
    }
    if (taxCondition) {
      body['tax_condition'] = taxCondition;
    }
    return this.http.post<Supplier>(`${this.baseUrl}/suppliers`, body);
  }

  renameSupplier(
    supplierId: string,
    name: string,
    taxId?: string | null,
    taxCondition?: TaxCondition | null,
    city?: string | null,
  ): Observable<Supplier> {
    return this.http.put<Supplier>(`${this.baseUrl}/suppliers/${supplierId}`, {
      name,
      city: city ?? null,
      tax_id: taxId ?? null,
      tax_condition: taxCondition ?? null,
    });
  }

  deleteSupplier(supplierId: string): Observable<void> {
    return this.http.delete<void>(`${this.baseUrl}/suppliers/${supplierId}`);
  }

  exportSuppliers(format: 'xlsx' | 'csv'): Observable<Blob> {
    const params = new HttpParams().set('format', format);
    return this.http.get(`${this.baseUrl}/suppliers/export`, {
      params,
      responseType: 'blob',
    });
  }

  importSuppliers(payload: ImportPartiesRequest): Observable<ImportPartiesResult> {
    return this.http.post<ImportPartiesResult>(`${this.baseUrl}/suppliers/import`, payload);
  }

  listOrders(filters?: PurchaseOrderFilters): Observable<PurchaseOrder[]> {
    let params = new HttpParams();
    if (filters?.supplierId) {
      params = params.set('supplier_id', filters.supplierId);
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
    return this.http.get<PurchaseOrder[]>(`${this.baseUrl}/purchase-orders`, { params });
  }

  createOrder(payload: CreatePurchaseOrderRequest): Observable<PurchaseOrder> {
    return this.http.post<PurchaseOrder>(`${this.baseUrl}/purchase-orders`, payload);
  }

  updateOrder(orderId: string, payload: UpdatePurchaseOrderRequest): Observable<PurchaseOrder> {
    return this.http.put<PurchaseOrder>(`${this.baseUrl}/purchase-orders/${orderId}`, payload);
  }

  confirmOrder(orderId: string): Observable<PurchaseOrder> {
    return this.http.post<PurchaseOrder>(
      `${this.baseUrl}/purchase-orders/${orderId}/confirm`,
      {},
    );
  }

  deliverOrder(orderId: string): Observable<PurchaseOrder> {
    return this.http.post<PurchaseOrder>(
      `${this.baseUrl}/purchase-orders/${orderId}/deliver`,
      {},
    );
  }

  cancelOrder(orderId: string): Observable<PurchaseOrder> {
    return this.http.post<PurchaseOrder>(`${this.baseUrl}/purchase-orders/${orderId}/cancel`, {});
  }

  deleteOrder(orderId: string): Observable<void> {
    return this.http.delete<void>(`${this.baseUrl}/purchase-orders/${orderId}`);
  }

  batchDeleteOrders(orderIds: string[]): Observable<BatchDeletePurchaseOrdersResult> {
    return this.http.post<BatchDeletePurchaseOrdersResult>(
      `${this.baseUrl}/purchase-orders/batch/delete`,
      { order_ids: orderIds },
    );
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

  batchConfirmOrders(orderIds: string[]): Observable<BatchPurchaseOperationResult> {
    return this.http.post<BatchPurchaseOperationResult>(
      `${this.baseUrl}/purchase-orders/batch/confirm`,
      { order_ids: orderIds },
    );
  }

  batchDeliverOrders(orderIds: string[]): Observable<BatchPurchaseOperationResult> {
    return this.http.post<BatchPurchaseOperationResult>(
      `${this.baseUrl}/purchase-orders/batch/deliver`,
      { order_ids: orderIds },
    );
  }

  batchPayOrders(
    orderIds: string[],
    cashAccountId: string,
    description?: string | null,
  ): Observable<BatchPurchaseOperationResult> {
    return this.http.post<BatchPurchaseOperationResult>(
      `${this.baseUrl}/purchase-orders/batch/payments`,
      {
        order_ids: orderIds,
        cash_account_id: cashAccountId,
        description: description ?? null,
      },
    );
  }
}
