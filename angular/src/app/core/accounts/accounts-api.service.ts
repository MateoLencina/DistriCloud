import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  AccountsDirectoryOverview,
  AccountStatement,
  CreateCreditNoteRequest,
  CreditNote,
  FifoAccountPaymentRequest,
  FifoPaymentResult,
  ImportContactsFileRequest,
  ImportContactsResult,
  OrderKind,
  PartyKind,
} from './accounts.models';

@Injectable({ providedIn: 'root' })
export class AccountsApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = `${environment.apiBaseUrl}/accounts`;

  listContactsDirectory(options?: {
    partyType?: 'ALL' | 'CUSTOMER' | 'SUPPLIER';
    onlyWithBalance?: boolean;
    search?: string;
  }): Observable<AccountsDirectoryOverview> {
    let params = new HttpParams();
    if (options?.partyType) {
      params = params.set('party_type', options.partyType);
    }
    if (options?.onlyWithBalance) {
      params = params.set('only_with_balance', 'true');
    }
    if (options?.search?.trim()) {
      params = params.set('search', options.search.trim());
    }
    return this.http.get<AccountsDirectoryOverview>(`${this.baseUrl}/contacts`, { params });
  }

  getCustomerStatement(
    customerId: string,
    startDate?: string,
    endDate?: string,
  ): Observable<AccountStatement> {
    let params = new HttpParams();
    if (startDate) {
      params = params.set('start_date', startDate);
    }
    if (endDate) {
      params = params.set('end_date', endDate);
    }
    return this.http.get<AccountStatement>(`${this.baseUrl}/customers/${customerId}/statement`, {
      params,
    });
  }

  getSupplierStatement(
    supplierId: string,
    startDate?: string,
    endDate?: string,
  ): Observable<AccountStatement> {
    let params = new HttpParams();
    if (startDate) {
      params = params.set('start_date', startDate);
    }
    if (endDate) {
      params = params.set('end_date', endDate);
    }
    return this.http.get<AccountStatement>(`${this.baseUrl}/suppliers/${supplierId}/statement`, {
      params,
    });
  }

  registerCustomerFifoPayment(
    customerId: string,
    payload: FifoAccountPaymentRequest,
  ): Observable<FifoPaymentResult> {
    return this.http.post<FifoPaymentResult>(
      `${this.baseUrl}/customers/${customerId}/fifo-payment`,
      payload,
    );
  }

  registerSupplierFifoPayment(
    supplierId: string,
    payload: FifoAccountPaymentRequest,
  ): Observable<FifoPaymentResult> {
    return this.http.post<FifoPaymentResult>(
      `${this.baseUrl}/suppliers/${supplierId}/fifo-payment`,
      payload,
    );
  }

  listCreditNotes(options?: {
    orderType?: OrderKind;
    customerId?: string;
    supplierId?: string;
  }): Observable<CreditNote[]> {
    let params = new HttpParams();
    if (options?.orderType) {
      params = params.set('order_type', options.orderType);
    }
    if (options?.customerId) {
      params = params.set('customer_id', options.customerId);
    }
    if (options?.supplierId) {
      params = params.set('supplier_id', options.supplierId);
    }
    return this.http.get<CreditNote[]>(`${this.baseUrl}/credit-notes`, { params });
  }

  createCreditNote(payload: CreateCreditNoteRequest): Observable<CreditNote> {
    return this.http.post<CreditNote>(`${this.baseUrl}/credit-notes`, payload);
  }

  exportContacts(
    format: 'xlsx' | 'csv',
    partyType: 'ALL' | PartyKind = 'ALL',
  ): Observable<Blob> {
    const params = new HttpParams()
      .set('format', format)
      .set('party_type', partyType);
    return this.http.get(`${this.baseUrl}/contacts/export`, {
      params,
      responseType: 'blob',
    });
  }

  importContacts(payload: ImportContactsFileRequest): Observable<ImportContactsResult> {
    return this.http.post<ImportContactsResult>(`${this.baseUrl}/contacts/import`, payload);
  }
}
