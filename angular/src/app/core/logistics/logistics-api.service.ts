import { HttpClient } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  ApplyPhysicalInventoryRequest,
  ApplyPhysicalInventoryResponse,
  LogisticsTab,
  PickingSheetResponse,
  RouteSheetResponse,
} from './logistics.models';

export interface PendingLogisticsLaunch {
  tab: LogisticsTab;
  orderIds?: string[];
}

@Injectable({ providedIn: 'root' })
export class LogisticsApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = `${environment.apiBaseUrl}/logistics`;

  private readonly _pendingLaunch = signal<PendingLogisticsLaunch | null>(null);

  prepareLaunch(tab: LogisticsTab, orderIds?: string[]): void {
    this._pendingLaunch.set({
      tab,
      orderIds: orderIds ? [...orderIds] : undefined,
    });
  }

  consumePendingLaunch(): PendingLogisticsLaunch | null {
    const launch = this._pendingLaunch();
    if (launch) {
      this._pendingLaunch.set(null);
    }
    return launch;
  }

  buildPickingSheet(saleOrderIds: string[]): Observable<PickingSheetResponse> {
    return this.http.post<PickingSheetResponse>(`${this.baseUrl}/picking-sheet`, {
      sale_order_ids: saleOrderIds,
    });
  }

  buildRouteSheet(saleOrderIds: string[]): Observable<RouteSheetResponse> {
    return this.http.post<RouteSheetResponse>(`${this.baseUrl}/route-sheet`, {
      sale_order_ids: saleOrderIds,
    });
  }

  applyPhysicalInventory(
    payload: ApplyPhysicalInventoryRequest,
  ): Observable<ApplyPhysicalInventoryResponse> {
    return this.http.post<ApplyPhysicalInventoryResponse>(
      `${this.baseUrl}/physical-inventory`,
      payload,
    );
  }
}
