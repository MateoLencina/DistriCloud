import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { Observable, tap } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  AuditEvent,
  InvoiceDesignSettings,
  SystemSettings,
  UpdateSystemSettingsRequest,
  createDefaultInvoiceDesign,
} from './settings.models';

const SETTINGS_CACHE_KEY = 'districloud_system_settings';

@Injectable({ providedIn: 'root' })
export class SettingsApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = `${environment.apiBaseUrl}/settings`;

  readonly cachedSettings = signal<SystemSettings | null>(this.readStoredSettings());
  readonly companyName = computed(() => this.cachedSettings()?.company_name || 'DistriCloud');
  readonly showOrderMarginPreview = computed<boolean>(
    () => this.cachedSettings()?.show_order_margin_preview ?? true,
  );
  readonly invoiceDesign = computed<InvoiceDesignSettings>(
    () => this.cachedSettings()?.invoice_design ?? createDefaultInvoiceDesign(),
  );

  getSettings(): Observable<SystemSettings> {
    return this.http
      .get<SystemSettings>(this.baseUrl)
      .pipe(tap((cfg) => this.persistCache(cfg)));
  }

  updateSettings(payload: UpdateSystemSettingsRequest): Observable<SystemSettings> {
    return this.http
      .put<SystemSettings>(this.baseUrl, payload)
      .pipe(tap((cfg) => this.persistCache(cfg)));
  }

  updateInvoiceDesign(payload: InvoiceDesignSettings): Observable<SystemSettings> {
    return this.http.put<SystemSettings>(`${this.baseUrl}/invoice-design`, payload).pipe(
      tap((cfg) => {
        this.persistCache(cfg);
        localStorage.removeItem('districloud_invoice_cols_sale');
        localStorage.removeItem('districloud_invoice_cols_purchase');
      }),
    );
  }

  listAuditEvents(): Observable<AuditEvent[]> {
    return this.http.get<AuditEvent[]>(`${this.baseUrl}/audit-events`);
  }

  downloadBackupZip(): Observable<Blob> {
    return this.http.get(`${this.baseUrl}/backup`, { responseType: 'blob' });
  }

  private persistCache(cfg: SystemSettings): void {
    this.cachedSettings.set(cfg);
    localStorage.setItem(SETTINGS_CACHE_KEY, JSON.stringify(cfg));
  }

  private readStoredSettings(): SystemSettings | null {
    const raw = localStorage.getItem(SETTINGS_CACHE_KEY);
    if (!raw) {
      return null;
    }
    try {
      return JSON.parse(raw) as SystemSettings;
    } catch {
      localStorage.removeItem(SETTINGS_CACHE_KEY);
      return null;
    }
  }
}
