import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { PromotionsComponent } from './promotions.component';

describe('PromotionsComponent', () => {
  let httpMock: HttpTestingController;

  beforeEach(async () => {
    localStorage.clear();
    await TestBed.configureTestingModule({
      imports: [PromotionsComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
    localStorage.clear();
  });

  it('creates temporary/bulk promotions and builds WhatsApp active offers message', () => {
    const fixture = TestBed.createComponent(PromotionsComponent);
    const component = fixture.componentInstance;
    fixture.detectChanges();

    httpMock.expectOne('http://localhost:8000/api/v1/promotions').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([
      {
        id: 'p1',
        code: '100',
        name: 'Producto A',
        category_id: 'cat1',
        category_name: 'Comestibles',
        current_stock: 30,
        cost_price_1: '650.00',
        cost_price_2: null,
        margin_percent: '30.00',
        suggested_sale_price: '845.00',
        sale_price: '1000.00',
        is_active: true,
        created_at: '2026-12-29T10:00:00Z',
      },
    ]);
    httpMock.expectOne('http://localhost:8000/api/v1/categories').flush([
      { id: 'cat1', name: 'Comestibles' },
    ]);

    component.openNewPromoModal('BULK_PRICE');
    component.onProductPicked(component.products()[0]);
    component.minQuantity = 12;
    component.packPrice = 10000;
    expect(component.unitBulkPreview()).toBe(833.33);
    expect(component.canSavePromo()).toBe(true);

    component.onSubmitPromo();
    const createReq = httpMock.expectOne('http://localhost:8000/api/v1/promotions');
    expect(createReq.request.method).toBe('POST');
    expect(createReq.request.body.promotion_type).toBe('BULK_PRICE');
    expect(createReq.request.body.min_quantity).toBe(12);
    expect(createReq.request.body.pack_price).toBe(10000);
    createReq.flush({
      id: 'pr1',
      name: 'Bulto x12 Producto A',
      promotion_type: 'BULK_PRICE',
      status: 'ACTIVE',
      is_active: true,
      start_date: component.startDate,
      end_date: null,
      product_id: 'p1',
      product_code: '100',
      product_name: 'Producto A',
      product_base_price: '1000.00',
      category_id: null,
      category_name: null,
      promo_price: null,
      min_quantity: 12,
      pack_price: '10000.00',
      pay_quantity: null,
      discount_percent: null,
      threshold_amount: null,
      notes: null,
      created_at: '2026-12-29T12:00:00Z',
    });

    expect(component.activeCount()).toBe(1);
    component.copyWhatsAppSummary();
    expect(component.whatsappPreviewText()).toContain('Bulto x12 Producto A');
    expect(component.whatsappPreviewText()).toContain('12 u. x');
  });
});
