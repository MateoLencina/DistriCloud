import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { DashboardComponent } from './dashboard.component';

describe('DashboardComponent (Tablero Ejecutivo Odoo Enterprise)', () => {
  let httpMock: HttpTestingController;

  beforeEach(async () => {
    localStorage.clear();
    localStorage.setItem('districloud_access_token', 'test-token');
    localStorage.setItem(
      'districloud_user',
      JSON.stringify({
        id: '11111111-1111-1111-1111-111111111111',
        full_name: 'Mateo Lencina',
        email: 'admin@districloud.com',
        role: 'ADMIN',
        is_active: true,
        created_at: '2026-12-23T12:00:00Z',
      }),
    );

    await TestBed.configureTestingModule({
      imports: [DashboardComponent],
      providers: [provideRouter([]), provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
    localStorage.clear();
  });

  it('loads live executive KPIs, operational queues and recent orders', () => {
    const fixture = TestBed.createComponent(DashboardComponent);
    fixture.detectChanges();

    httpMock.expectOne('http://localhost:8000/api/v1/system/dashboard').flush({
      company_name: 'Distribuidora Lencina',
      sales_draft_count: 2,
      sales_to_deliver_count: 4,
      sales_unpaid_count: 3,
      purchases_to_receive_count: 1,
      purchases_unpaid_count: 1,
      today_orders_count: 5,
      today_sales_total: '48500.00',
      month_delivered_revenue: '320000.00',
      month_net_profit: '64000.00',
      month_net_margin_percent: '20.0',
      total_cash_balance: '145000.00',
      total_receivable: '38000.00',
      total_payable: '12000.00',
      active_products_count: 120,
      critical_stock_count: 6,
      customers_count: 24,
      suppliers_count: 8,
      active_promotions_count: 3,
      recent_sales: [
        {
          id: 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',
          order_number: 'PV-00042',
          party_name: 'Kiosco Central',
          delivery_status: 'CONFIRMED',
          payment_status: 'PENDING',
          total_amount: '15200.00',
          remaining_amount: '15200.00',
          created_at: '2026-12-29T14:30:00Z',
        },
      ],
      recent_purchases: [
        {
          id: 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',
          order_number: 'PC-00018',
          party_name: 'Mayorista El Rey',
          delivery_status: 'DELIVERED',
          payment_status: 'PAID',
          total_amount: '82000.00',
          remaining_amount: '0.00',
          created_at: '2026-12-29T11:00:00Z',
        },
      ],
    });

    httpMock.expectOne('http://localhost:8000/api/v1/system/overview').flush({
      app_name: 'DistriCloud API',
      version: '0.1.0',
      environment: 'test',
      cloud_ready: true,
      modules: [],
    });

    fixture.detectChanges();
    const text = (fixture.nativeElement as HTMLElement).textContent ?? '';

    expect(text).toContain('Distribuidora Lencina');
    expect(text).toContain('Mateo Lencina');
    expect(text).toContain('PV-00042');
    expect(text).toContain('Kiosco Central');
    expect(text).toContain('PC-00018');
    expect(text).toContain('Mayorista El Rey');
    expect(fixture.componentInstance.dashboard().sales_to_deliver_count).toBe(4);
    expect(fixture.componentInstance.dashboard().critical_stock_count).toBe(6);
  });
});
