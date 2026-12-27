import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import { FiscalProfile, UpdateFiscalProfileRequest } from './fiscal.models';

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
}
