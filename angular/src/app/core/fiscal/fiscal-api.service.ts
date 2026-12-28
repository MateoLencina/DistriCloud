import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  ArcaConnectionTestResult,
  FiscalProfile,
  GenerateCsrResponse,
  UpdateFiscalProfileRequest,
} from './fiscal.models';

@Injectable({ providedIn: 'root' })
export class FiscalApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = environment.apiBaseUrl;

  getProfile(): Observable<FiscalProfile> {
    return this.http.get<FiscalProfile>(`${this.baseUrl}/fiscal-profile`);
  }

  updateProfile(payload: UpdateFiscalProfileRequest): Observable<FiscalProfile> {
    return this.http.put<FiscalProfile>(`${this.baseUrl}/fiscal-profile`, payload);
  }

  generateCsr(cuit: string, businessName: string | null): Observable<GenerateCsrResponse> {
    return this.http.post<GenerateCsrResponse>(`${this.baseUrl}/fiscal-profile/generate-csr`, {
      cuit,
      business_name: businessName,
    });
  }

  testConnection(): Observable<ArcaConnectionTestResult> {
    return this.http.post<ArcaConnectionTestResult>(
      `${this.baseUrl}/fiscal-profile/test-connection`,
      {},
    );
  }
}
