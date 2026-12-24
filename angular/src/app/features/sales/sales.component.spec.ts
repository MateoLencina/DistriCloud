import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { SalesComponent } from './sales.component';

describe('SalesComponent', () => {
  let httpMock: HttpTestingController;

  beforeEach(async () => {
    localStorage.clear();
    await TestBed.configureTestingModule({
      imports: [SalesComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
    localStorage.clear();
  });

  it('shows red Odoo stock badge when selling 8 with 6 in system, applies 3-tier discounts, and toggles invoice columns', () => {
    const fixture = TestBed.createComponent(SalesComponent);
    const component = fixture.componentInstance;
    fixture.detectChanges();

    httpMock.expectOne('http://localhost:8000/api/v1/customers').flush([
      {
        id: 'c1',
        name: 'Kiosco El Sol',
        address: 'San Martín 450',
        phone: null,
        email: 'sol@kiosco.com',
        pending_balance: '0.00',
        created_at: '2026-12-24T12:00:00Z',
      },
    ]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([
      {
        id: 'p1',
        code: '10',
        name: 'Alfajor Triple',
        category_id: null,
        category_name: 'Sin categoría',
        current_stock: 6,
        cost_price_1: '600.00',
        cost_price_2: null,
        margin_percent: '30.00',
        suggested_sale_price: '780.00',
        sale_price: '1000.00',
        is_active: true,
        created_at: '2026-12-24T12:00:00Z',
      },
    ]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([
      {
        id: 'a1',
        name: 'Caja (Efectivo)',
        account_type: 'CASH',
        current_balance: '5000.00',
        is_active: true,
        created_at: '2026-12-24T12:00:00Z',
      },
    ]);
    httpMock.expectOne('http://localhost:8000/api/v1/sale-orders').flush([]);

    component.openNewOrderForm();
    // Vender 8 cuando en sistema hay 6: no bloquea, pero el badge pasa a rojo (.insufficient)
    component.updateLineField(0, 'quantity', 8);
    component.updateLineField(0, 'discount_percent', 10);
    component.globalDiscountPercent.set(5);
    component.globalDiscountAmount.set(60);
    fixture.detectChanges();

    // 8 * 1000 * 0.90 = 7200 subtotal; 5% de 7200 (360) + 60 = 420 dto -> Total 6780
    expect(component.draftSubtotal()).toBe(7200);
    expect(component.draftGlobalDiscount()).toBe(420);
    expect(component.draftTotal()).toBe(6780);
    expect(component.canSaveOrder()).toBe(true);

    const badge = (fixture.nativeElement as HTMLElement).querySelector('.stock-icon');
    expect(badge?.classList.contains('insufficient')).toBe(true);

    component.onSubmitOrder();
    const createReq = httpMock.expectOne('http://localhost:8000/api/v1/sale-orders');
    expect(createReq.request.body.total_amount).toBeUndefined();
    expect(createReq.request.body.global_discount_percent).toBe(5);
    expect(createReq.request.body.global_discount_amount).toBe(60);

    const savedOrder = {
      id: 'so12345678',
      customer_id: 'c1',
      customer_name: 'Kiosco El Sol',
      delivery_status: 'CONFIRMED' as const,
      payment_status: 'PENDING' as const,
      subtotal_amount: '7200.00',
      global_discount_percent: '5.00',
      global_discount_amount: '60.00',
      discount_amount: '420.00',
      total_amount: '6780.00',
      paid_amount: '0.00',
      remaining_amount: '6780.00',
      notes: null,
      created_by_id: 'u1',
      created_at: '2026-12-24T12:00:00Z',
      delivered_at: null,
      lines: [
        {
          id: 'sl1',
          product_id: 'p1',
          product_code: '10',
          product_name: 'Alfajor Triple',
          quantity: 8,
          unit_price: '1000.00',
          discount_percent: '10.00',
          unit_cost_snapshot: '600.00',
          line_total: '7200.00',
        },
      ],
    };
    createReq.flush(savedOrder);

    httpMock.expectOne('http://localhost:8000/api/v1/sale-orders').flush([savedOrder]);
    httpMock.expectOne('http://localhost:8000/api/v1/customers').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([]);

    // Abrir factura y verificar columnas seleccionables
    component.openInvoiceViewer(savedOrder);
    fixture.detectChanges();
    expect((fixture.nativeElement as HTMLElement).textContent).toContain(
      'FACTURA / REMITO DE VENTA',
    );
    expect((fixture.nativeElement as HTMLElement).textContent).toContain('Cantidad Vendida');
  });
});
