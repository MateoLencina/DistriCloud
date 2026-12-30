import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { LogisticsApiService } from '../../core/logistics/logistics-api.service';
import { LogisticsComponent } from './logistics.component';

describe('LogisticsComponent (Picking Consolidado, Hoja de Ruta e Inventario Físico)', () => {
  let httpMock: HttpTestingController;

  const sampleCustomers = [
    {
      id: 'cust-1',
      name: 'Kiosco Centro',
      city: 'Concepción del Uruguay',
      address: 'San Martín 450',
      phone: '3442-555111',
      email: null,
      tax_id: null,
      tax_condition: null,
      pending_balance: '6000.00',
      created_at: '2026-12-30T10:00:00Z',
    },
  ];

  const sampleOrders = [
    {
      id: 'ord-1',
      order_number: 'S00010',
      customer_id: 'cust-1',
      customer_name: 'Kiosco Centro',
      invoice_type: 'X',
      fiscal_voucher_number: null,
      cae: null,
      cae_due_date: null,
      delivery_status: 'CONFIRMED',
      payment_status: 'PENDING',
      subtotal_amount: '6000.00',
      global_discount_percent: '0.00',
      global_discount_amount: '0.00',
      discount_amount: '0.00',
      net_amount: '6000.00',
      vat_amount: '0.00',
      total_amount: '6000.00',
      total_cost_snapshot: '4000.00',
      gross_margin_amount: '2000.00',
      gross_margin_percent: '50.00',
      paid_amount: '0.00',
      remaining_amount: '6000.00',
      notes: 'Entregar al mediodía',
      created_at: '2026-12-30T11:00:00Z',
      delivered_at: null,
      lines: [
        {
          id: 'line-1',
          product_id: 'prod-1',
          product_code: '201',
          product_name: 'Yerba Mate 1kg',
          quantity: 2,
          unit_price: '3000.00',
          discount_percent: '0.00',
          vat_rate: '21.00',
          unit_cost_snapshot: '2000.00',
          line_total: '6000.00',
        },
      ],
    },
  ];

  const sampleProducts = [
    {
      id: 'prod-1',
      code: '201',
      name: 'Yerba Mate 1kg',
      category_id: 'cat-1',
      category_name: 'Comestibles',
      current_stock: -3,
      cost_price_1: '2000.00',
      cost_price_2: null,
      margin_percent: '50.00',
      suggested_sale_price: '3000.00',
      sale_price: '3000.00',
      vat_rate: '21.00',
      is_active: true,
      created_at: '2026-12-30T10:00:00Z',
    },
  ];

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [LogisticsComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  function flushInitialWorkspace(): void {
    httpMock.expectOne('http://localhost:8000/api/v1/customers').flush(sampleCustomers);
    httpMock
      .expectOne(
        (r) =>
          r.url === 'http://localhost:8000/api/v1/sale-orders' &&
          r.params.get('exclude_cancelled') === 'true',
      )
      .flush(sampleOrders);
    httpMock.expectOne('http://localhost:8000/api/v1/categories').flush([
      { id: 'cat-1', name: 'Comestibles', created_at: '2026-12-30T09:00:00Z' },
    ]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush(sampleProducts);
  }

  it('auto-generates Picking Sheet when launched from Sales and toggles interactive checklist', () => {
    const logisticsApi = TestBed.inject(LogisticsApiService);
    logisticsApi.prepareLaunch('picking', ['ord-1']);

    const fixture = TestBed.createComponent(LogisticsComponent);
    const comp = fixture.componentInstance;
    fixture.detectChanges();

    flushInitialWorkspace();

    const pickingReq = httpMock.expectOne(
      'http://localhost:8000/api/v1/logistics/picking-sheet',
    );
    expect(pickingReq.request.body).toEqual({ sale_order_ids: ['ord-1'] });
    pickingReq.flush({
      generated_at: '2026-12-30T12:00:00Z',
      orders_count: 1,
      distinct_products_count: 1,
      total_units: 2,
      shortage_products_count: 1,
      order_numbers: ['S00010'],
      items: [
        {
          product_id: 'prod-1',
          product_code: '201',
          product_name: 'Yerba Mate 1kg',
          category_name: 'Comestibles',
          total_quantity: 2,
          pending_deduction_quantity: 2,
          current_stock: -3,
          projected_remaining_stock: -5,
          has_stock_shortage: true,
          shortage_quantity: 2,
          allocations: [
            {
              order_id: 'ord-1',
              order_number: 'S00010',
              customer_name: 'Kiosco Centro',
              quantity: 2,
              delivery_status: 'CONFIRMED',
            },
          ],
        },
      ],
    });

    fixture.detectChanges();
    expect(comp.pickedCount()).toBe(0);
    comp.togglePickedProduct('prod-1');
    expect(comp.pickedCount()).toBe(1);
    expect((fixture.nativeElement as HTMLElement).textContent).toContain('Planilla Consolidada de Picking');
  });

  it('generates Route Sheet grouped by city and submits mass Physical Inventory adjustments', () => {
    const fixture = TestBed.createComponent(LogisticsComponent);
    const comp = fixture.componentInstance;
    fixture.detectChanges();

    flushInitialWorkspace();

    // 1. Generar Hoja de Ruta
    comp.selectTab('route');
    comp.toggleOrderSelection('ord-1');
    comp.generateRouteSheet();

    const routeReq = httpMock.expectOne('http://localhost:8000/api/v1/logistics/route-sheet');
    expect(routeReq.request.body).toEqual({ sale_order_ids: ['ord-1'] });
    routeReq.flush({
      generated_at: '2026-12-30T12:15:00Z',
      orders_count: 1,
      cities_count: 1,
      total_units: 2,
      total_order_amount: '6000.00',
      total_to_collect: '6000.00',
      undelivered_order_ids: ['ord-1'],
      city_groups: [
        {
          city: 'Concepción del Uruguay',
          stops_count: 1,
          total_units: 2,
          total_order_amount: '6000.00',
          total_to_collect: '6000.00',
          stops: [
            {
              order_id: 'ord-1',
              order_number: 'S00010',
              created_at: '2026-12-30T11:00:00Z',
              delivery_status: 'CONFIRMED',
              payment_status: 'PENDING',
              customer_id: 'cust-1',
              customer_name: 'Kiosco Centro',
              city: 'Concepción del Uruguay',
              address: 'San Martín 450',
              phone: '3442-555111',
              notes: 'Entregar al mediodía',
              lines_count: 1,
              total_units: 2,
              order_total: '6000.00',
              paid_amount: '0.00',
              amount_to_collect: '6000.00',
              customer_previous_balance: '0.00',
              customer_total_account_balance: '6000.00',
              lines_preview: [{ product_code: '201', product_name: 'Yerba Mate 1kg', quantity: 2 }],
            },
          ],
        },
      ],
    });
    fixture.detectChanges();
    expect((fixture.nativeElement as HTMLElement).textContent).toContain('Concepción del Uruguay');

    // 2. Inventario físico masivo: regularizar stock negativo -3 -> 10 (+13 u.)
    comp.selectTab('inventory');
    expect(comp.negativeStockProductsCount()).toBe(1);
    comp.onCountedInputChange('prod-1', '10');
    expect(comp.pendingInventoryDifferences().length).toBe(1);
    expect(comp.netInventoryUnitsDelta()).toBe(13);
    expect(comp.netInventoryValuationImpact()).toBe(26000);

    comp.inventoryNotes = 'Regularización depósito';
    comp.requestApplyPhysicalInventory();
    comp.executeConfirmedAction();

    const invReq = httpMock.expectOne(
      'http://localhost:8000/api/v1/logistics/physical-inventory',
    );
    expect(invReq.request.body).toEqual({
      notes: 'Regularización depósito',
      items: [{ product_id: 'prod-1', counted_stock: 10 }],
    });
    invReq.flush({
      applied_at: '2026-12-30T12:20:00Z',
      submitted_count: 1,
      adjusted_count: 1,
      unchanged_count: 0,
      net_units_delta: 13,
      net_valuation_impact: '26000.00',
      notes: 'Regularización depósito',
      adjustments: [
        {
          product_id: 'prod-1',
          product_code: '201',
          product_name: 'Yerba Mate 1kg',
          previous_stock: -3,
          counted_stock: 10,
          quantity_delta: 13,
          unit_cost: '2000.00',
          valuation_impact: '26000.00',
        },
      ],
    });

    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([
      { ...sampleProducts[0], current_stock: 10 },
    ]);
    expect(comp.pendingInventoryDifferences().length).toBe(0);
    expect(comp.negativeStockProductsCount()).toBe(0);
  });
});
