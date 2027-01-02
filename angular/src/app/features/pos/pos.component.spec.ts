import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { PosComponent } from './pos.component';

describe('PosComponent (Mostrador Rápido en 1 Clic + Listas de Precios + Vuelto)', () => {
  let httpMock: HttpTestingController;

  const sampleProduct = {
    id: 'prod-1',
    code: '201',
    name: 'Yerba Mate 1kg',
    category_id: 'cat-1',
    category_name: 'Comestibles',
    current_stock: 15,
    cost_price_1: '2000.00',
    cost_price_2: null,
    margin_percent: '50.00',
    suggested_sale_price: '3000.00',
    sale_price: '3000.00',
    vat_rate: '21.00',
    is_active: true,
    created_at: '2027-01-01T10:00:00Z',
  };

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [PosComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('applies customer PriceList automatically, computes cash change, and posts 1-click checkout', () => {
    const fixture = TestBed.createComponent(PosComponent);
    const comp = fixture.componentInstance;
    fixture.detectChanges();

    httpMock.expectOne('http://localhost:8000/api/v1/categories').flush([
      { id: 'cat-1', name: 'Comestibles', created_at: '2027-01-01T09:00:00Z' },
    ]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([sampleProduct]);
    httpMock.expectOne('http://localhost:8000/api/v1/customers').flush([
      {
        id: 'cust-may',
        name: 'Despensa Mayorista',
        city: 'Concepción del Uruguay',
        address: null,
        phone: null,
        email: null,
        price_list_id: 'pl-1',
        price_list_name: 'Mayorista -10%',
        pending_balance: '0.00',
        created_at: '2027-01-01T09:00:00Z',
      },
    ]);
    httpMock
      .expectOne('http://localhost:8000/api/v1/price-lists?only_active=true')
      .flush([
        {
          id: 'pl-1',
          name: 'Mayorista -10%',
          adjustment_percent: '-10.00',
          round_commercial: true,
          is_active: true,
          notes: null,
          assigned_customers_count: 1,
          created_at: '2027-01-01T09:00:00Z',
        },
      ]);
    httpMock
      .expectOne('http://localhost:8000/api/v1/promotions?only_active=true')
      .flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([
      {
        id: 'acc-cash',
        name: 'Caja Mostrador',
        account_type: 'CASH',
        current_balance: '10000.00',
        is_active: true,
        created_at: '2027-01-01T09:00:00Z',
      },
    ]);

    // Agregar 2 unidades a precio base ($3.000 x 2 = $6.000)
    comp.addProductToCart(sampleProduct);
    comp.addProductToCart(sampleProduct);
    expect(comp.cartTotal()).toBe(6000);

    // Al elegir cliente con Lista Mayorista -10% ($2.700 c/u x 2 = $5.400)
    comp.onCustomerChanged('cust-may');
    expect(comp.cart()[0].unitPrice).toBe(2700);
    expect(comp.cartTotal()).toBe(5400);

    // Paga con $10.000 -> Vuelto proyectado $4.600
    comp.setQuickTendered(10000);
    expect(comp.projectedChange()).toBe(4600);

    comp.submitCheckout();
    const postReq = httpMock.expectOne('http://localhost:8000/api/v1/pos/checkout');
    expect(postReq.request.body.customer_id).toBe('cust-may');
    expect(postReq.request.body.cash_account_id).toBe('acc-cash');
    expect(postReq.request.body.paid_amount).toBe(5400);
    expect(postReq.request.body.tendered_amount).toBe(10000);

    postReq.flush({
      order: {
        id: 'ord-pos-1',
        order_number: 'S00099',
        customer_id: 'cust-may',
        customer_name: 'Despensa Mayorista',
        delivery_status: 'DELIVERED',
        payment_status: 'PAID',
        subtotal_amount: '5400.00',
        global_discount_percent: '0.00',
        global_discount_amount: '0.00',
        discount_amount: '0.00',
        total_amount: '5400.00',
        paid_amount: '5400.00',
        remaining_amount: '0.00',
        notes: 'Venta Mostrador POS',
        created_by_id: 'u-1',
        created_at: '2027-01-01T12:00:00Z',
        delivered_at: '2027-01-01T12:00:00Z',
        lines: [
          {
            id: 'l-1',
            product_id: 'prod-1',
            product_code: '201',
            product_name: 'Yerba Mate 1kg',
            quantity: 2,
            unit_price: '2700.00',
            discount_percent: '0.00',
            unit_cost_snapshot: '2000.00',
            line_total: '5400.00',
          },
        ],
      },
      collected_amount: '5400.00',
      tendered_amount: '10000.00',
      change_amount: '4600.00',
      cash_account_name: 'Caja Mostrador',
    });

    httpMock
      .expectOne('http://localhost:8000/api/v1/products')
      .flush([{ ...sampleProduct, current_stock: 13 }]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([
      {
        id: 'acc-cash',
        name: 'Caja Mostrador',
        account_type: 'CASH',
        current_balance: '15400.00',
        is_active: true,
        created_at: '2027-01-01T09:00:00Z',
      },
    ]);

    fixture.detectChanges();
    expect(comp.cart().length).toBe(0);
    expect(comp.lastCheckout()?.change_amount).toBe('4600.00');
    expect((fixture.nativeElement as HTMLElement).textContent).toContain('Ticket S00099');
  });
});
