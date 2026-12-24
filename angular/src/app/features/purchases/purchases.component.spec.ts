import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { PurchasesComponent } from './purchases.component';

describe('PurchasesComponent', () => {
  let httpMock: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [PurchasesComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('creates a purchase order preloading product cost and delivers it to add stock', () => {
    const fixture = TestBed.createComponent(PurchasesComponent);
    const component = fixture.componentInstance;
    fixture.detectChanges();

    httpMock.expectOne('http://localhost:8000/api/v1/suppliers').flush([
      { id: 's1', name: 'Arcor', created_at: '2026-12-24T12:00:00Z' },
    ]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([
      {
        id: 'p1',
        code: '1',
        name: 'Alfajor Triple',
        category_id: null,
        category_name: 'Sin categoría',
        current_stock: 5,
        cost_price_1: '700.00',
        cost_price_2: null,
        margin_percent: '30.00',
        suggested_sale_price: '910.00',
        sale_price: '900.00',
        is_active: true,
        created_at: '2026-12-24T12:00:00Z',
      },
    ]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([
      {
        id: 'a1',
        name: 'Caja (Efectivo)',
        account_type: 'CASH',
        current_balance: '10000.00',
        is_active: true,
        created_at: '2026-12-24T12:00:00Z',
      },
    ]);
    httpMock.expectOne('http://localhost:8000/api/v1/purchase-orders').flush([]);

    component.openNewOrderForm();
    expect(component.draftLines()[0].unit_cost).toBe(700);
    component.updateLineField(0, 'quantity', 10);
    expect(component.draftTotal()).toBe(7000);

    component.onSubmitOrder();
    const createReq = httpMock.expectOne('http://localhost:8000/api/v1/purchase-orders');
    expect(createReq.request.method).toBe('POST');
    expect(createReq.request.body.lines[0].quantity).toBe(10);

    const savedOrder = {
      id: 'o1',
      supplier_id: 's1',
      supplier_name: 'Arcor',
      delivery_status: 'CONFIRMED' as const,
      payment_status: 'PENDING' as const,
      subtotal_amount: '7000.00',
      global_discount_percent: '0.00',
      global_discount_amount: '0.00',
      discount_amount: '0.00',
      total_amount: '7000.00',
      paid_amount: '0.00',
      remaining_amount: '7000.00',
      notes: null,
      created_by_id: 'u1',
      created_at: '2026-12-24T12:00:00Z',
      delivered_at: null,
      lines: [
        {
          id: 'l1',
          product_id: 'p1',
          product_code: '1',
          product_name: 'Alfajor Triple',
          quantity: 10,
          unit_cost: '700.00',
          discount_percent: '0.00',
          line_total: '7000.00',
        },
      ],
    };
    createReq.flush(savedOrder);

    httpMock.expectOne('http://localhost:8000/api/v1/purchase-orders').flush([savedOrder]);
    httpMock.expectOne('http://localhost:8000/api/v1/suppliers').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([]);

    // Marcar como entregado (+Stock)
    component.onDeliverOrder(savedOrder);
    const delivReq = httpMock.expectOne(
      'http://localhost:8000/api/v1/purchase-orders/o1/deliver',
    );
    expect(delivReq.request.method).toBe('POST');
    delivReq.flush({ ...savedOrder, delivery_status: 'DELIVERED' });
    httpMock.expectOne('http://localhost:8000/api/v1/purchase-orders').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/suppliers').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([]);
  });
});
