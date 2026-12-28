import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { SettingsComponent } from './settings.component';

describe('SettingsComponent', () => {
  let httpMock: HttpTestingController;

  beforeEach(async () => {
    localStorage.clear();
    localStorage.setItem('districloud_access_token', 'test-token');
    localStorage.setItem(
      'districloud_user',
      JSON.stringify({
        id: 'u-admin',
        full_name: 'Mateo Admin',
        email: 'admin@districloud.com',
        role: 'ADMIN',
        is_active: true,
        created_at: '2026-12-28T10:00:00Z',
      }),
    );

    await TestBed.configureTestingModule({
      imports: [SettingsComponent],
      providers: [provideRouter([]), provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
    localStorage.clear();
  });

  it('switches dark/light theme, updates commercial settings and loads audit events', () => {
    const fixture = TestBed.createComponent(SettingsComponent);
    const component = fixture.componentInstance;
    fixture.detectChanges();

    httpMock.expectOne('http://localhost:8000/api/v1/settings').flush({
      id: 'cfg-1',
      company_name: 'DistriCloud',
      company_phone: null,
      company_address: null,
      company_email: null,
      default_margin_percent: '30.00',
      price_rounding_step: 1,
      allow_negative_stock_delivery: true,
      default_min_stock_alert: 0,
      default_order_initial_status: 'DRAFT',
      sale_order_prefix: 'S',
      purchase_order_prefix: 'P',
      hide_cancelled_orders_by_default: true,
      default_cash_account_id: null,
      updated_at: '2026-12-28T12:00:00Z',
    });
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/expense-categories').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/auth/users').flush([]);

    // Cambiar a Modo Oscuro actualiza data-theme="dark"
    component.setThemeMode('dark');
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark');
    component.setThemeMode('light');
    expect(document.documentElement.getAttribute('data-theme')).toBe('light');

    // Guardar reglas comerciales en pestaña Negocio
    component.selectTab('negocio');
    component.companyName = 'Distribuidora Mateo';
    component.priceRoundingStep = 50;
    component.saleOrderPrefix = 'PV-';
    component.showOrderMarginPreview = false;
    component.onSaveSettings();

    const saveReq = httpMock.expectOne('http://localhost:8000/api/v1/settings');
    expect(saveReq.request.method).toBe('PUT');
    expect(saveReq.request.body.price_rounding_step).toBe(50);
    expect(saveReq.request.body.sale_order_prefix).toBe('PV-');
    expect(saveReq.request.body.show_order_margin_preview).toBe(false);
    saveReq.flush({
      id: 'cfg-1',
      company_name: 'Distribuidora Mateo',
      company_phone: null,
      company_address: null,
      company_email: null,
      default_margin_percent: '30.00',
      price_rounding_step: 50,
      allow_negative_stock_delivery: true,
      default_min_stock_alert: 0,
      default_order_initial_status: 'DRAFT',
      sale_order_prefix: 'PV-',
      purchase_order_prefix: 'P',
      hide_cancelled_orders_by_default: true,
      default_cash_account_id: null,
      updated_at: '2026-12-28T12:05:00Z',
    });

    // Abrir pestaña Respaldos y Auditoría carga eventos
    component.selectTab('respaldos');
    httpMock.expectOne('http://localhost:8000/api/v1/settings/audit-events').flush([
      {
        occurred_at: '2026-12-28T12:05:00Z',
        category: 'SALE',
        title: 'Pedido de Venta PV-00001 (DELIVERED)',
        detail: 'Kiosco Centro • Total $5000.00',
        actor_name: 'Mateo Admin',
      },
    ]);
    expect(component.auditEvents().length).toBe(1);

    // Diseñador Visual de Comprobantes (#40): aplicar plantilla de 1 clic, vista previa en vivo y guardado
    component.selectTab('comprobantes');
    fixture.detectChanges();
    const host = fixture.nativeElement as HTMLElement;
    expect(host.textContent).toContain('Vista Previa en Tiempo Real');
    expect(host.querySelector('.invoice-sheet')).not.toBeNull();

    component.applyInvoicePreset('MODERN_BRAND');
    component.patchDesign('accent_color', '#1e3a8a');
    component.patchDesign('paper_format', 'A5');
    component.patchSaleColumn('show_discount', false);
    fixture.detectChanges();

    expect(host.querySelector('.invoice-sheet.preset-modern.paper-a5')).not.toBeNull();

    component.onSaveInvoiceDesign();
    const designReq = httpMock.expectOne('http://localhost:8000/api/v1/settings/invoice-design');
    expect(designReq.request.method).toBe('PUT');
    expect(designReq.request.body.template_preset).toBe('MODERN_BRAND');
    expect(designReq.request.body.accent_color).toBe('#1e3a8a');
    expect(designReq.request.body.paper_format).toBe('A5');
    expect(designReq.request.body.sale_columns.show_discount).toBe(false);
    designReq.flush({
      id: 'cfg-1',
      company_name: 'Distribuidora Mateo',
      company_phone: null,
      company_address: null,
      company_email: null,
      default_margin_percent: '30.00',
      price_rounding_step: 50,
      allow_negative_stock_delivery: true,
      default_min_stock_alert: 0,
      default_order_initial_status: 'DRAFT',
      sale_order_prefix: 'PV-',
      purchase_order_prefix: 'P',
      hide_cancelled_orders_by_default: true,
      default_cash_account_id: null,
      invoice_design: designReq.request.body,
      updated_at: '2026-12-28T12:10:00Z',
    });
  });
});
