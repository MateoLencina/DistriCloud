import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';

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

@Injectable({ providedIn: 'root' })
export class SystemApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = environment.apiBaseUrl;

  getOverview(): Observable<SystemOverview> {
    return this.http.get<SystemOverview>(`${this.baseUrl}/system/overview`);
  }
}
