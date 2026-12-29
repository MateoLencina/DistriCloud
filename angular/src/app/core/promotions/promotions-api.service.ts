import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import { Promotion, SavePromotionRequest } from './promotions.models';

@Injectable({ providedIn: 'root' })
export class PromotionsApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = `${environment.apiBaseUrl}/promotions`;

  listPromotions(onlyActive = false): Observable<Promotion[]> {
    let params = new HttpParams();
    if (onlyActive) {
      params = params.set('only_active', 'true');
    }
    return this.http.get<Promotion[]>(this.baseUrl, { params });
  }

  createPromotion(payload: SavePromotionRequest): Observable<Promotion> {
    return this.http.post<Promotion>(this.baseUrl, payload);
  }

  updatePromotion(promotionId: string, payload: SavePromotionRequest): Observable<Promotion> {
    return this.http.put<Promotion>(`${this.baseUrl}/${promotionId}`, payload);
  }

  setPromotionStatus(promotionId: string, isActive: boolean): Observable<Promotion> {
    return this.http.patch<Promotion>(`${this.baseUrl}/${promotionId}/status`, {
      is_active: isActive,
    });
  }

  deletePromotion(promotionId: string): Observable<void> {
    return this.http.delete<void>(`${this.baseUrl}/${promotionId}`);
  }
}
