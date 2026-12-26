import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import { ManagementReport } from './reports.models';

@Injectable({ providedIn: 'root' })
export class ReportsApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = environment.apiBaseUrl;

  getManagementReport(filters?: {
    startDate?: string;
    endDate?: string;
  }): Observable<ManagementReport> {
    let params = new HttpParams();
    if (filters?.startDate) {
      params = params.set('start_date', filters.startDate);
    }
    if (filters?.endDate) {
      params = params.set('end_date', filters.endDate);
    }
    return this.http.get<ManagementReport>(`${this.baseUrl}/reports/management`, { params });
  }
}
