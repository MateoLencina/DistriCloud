import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  AgendaItem,
  AgendaItemKind,
  AgendaOverview,
  AgendaUrgencyStatus,
  CreateAgendaItemRequest,
  CreatePriceListRequest,
  PosCheckoutRequest,
  PosCheckoutResponse,
  PriceList,
  UpdateAgendaItemRequest,
  UpdatePriceListRequest,
} from './commercial.models';

@Injectable({ providedIn: 'root' })
export class CommercialApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = environment.apiBaseUrl;

  // Listas de Precios
  listPriceLists(onlyActive = false): Observable<PriceList[]> {
    let params = new HttpParams();
    if (onlyActive) {
      params = params.set('only_active', 'true');
    }
    return this.http.get<PriceList[]>(`${this.baseUrl}/price-lists`, { params });
  }

  createPriceList(payload: CreatePriceListRequest): Observable<PriceList> {
    return this.http.post<PriceList>(`${this.baseUrl}/price-lists`, payload);
  }

  updatePriceList(priceListId: string, payload: UpdatePriceListRequest): Observable<PriceList> {
    return this.http.put<PriceList>(`${this.baseUrl}/price-lists/${priceListId}`, payload);
  }

  deletePriceList(priceListId: string): Observable<void> {
    return this.http.delete<void>(`${this.baseUrl}/price-lists/${priceListId}`);
  }

  // Mostrador POS en 1 clic
  posCheckout(payload: PosCheckoutRequest): Observable<PosCheckoutResponse> {
    return this.http.post<PosCheckoutResponse>(`${this.baseUrl}/pos/checkout`, payload);
  }

  // Agenda Operativa y Vencimientos
  listAgenda(filters?: {
    urgency?: AgendaUrgencyStatus;
    kind?: AgendaItemKind;
    includeCompleted?: boolean;
  }): Observable<AgendaOverview> {
    let params = new HttpParams();
    if (filters?.urgency) {
      params = params.set('urgency', filters.urgency);
    }
    if (filters?.kind) {
      params = params.set('kind', filters.kind);
    }
    if (filters?.includeCompleted !== undefined) {
      params = params.set('include_completed', String(filters.includeCompleted));
    }
    return this.http.get<AgendaOverview>(`${this.baseUrl}/agenda`, { params });
  }

  createAgendaItem(payload: CreateAgendaItemRequest): Observable<AgendaItem> {
    return this.http.post<AgendaItem>(`${this.baseUrl}/agenda`, payload);
  }

  updateAgendaItem(itemId: string, payload: UpdateAgendaItemRequest): Observable<AgendaItem> {
    return this.http.put<AgendaItem>(`${this.baseUrl}/agenda/${itemId}`, payload);
  }

  setAgendaCompleted(itemId: string, isCompleted: boolean): Observable<AgendaItem> {
    return this.http.patch<AgendaItem>(`${this.baseUrl}/agenda/${itemId}/completion`, {
      is_completed: isCompleted,
    });
  }

  deleteAgendaItem(itemId: string): Observable<void> {
    return this.http.delete<void>(`${this.baseUrl}/agenda/${itemId}`);
  }
}
