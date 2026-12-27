import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { calculateSuggestedSalePrice } from '../../core/catalog/catalog.models';
import { CatalogComponent } from './catalog.component';

describe('CatalogComponent', () => {
  let httpMock: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [CatalogComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('calculates suggested sale price from cost_price_1 + margin and preserves manual rounding', () => {
    expect(calculateSuggestedSalePrice(835, 30)).toBe(1085.5);

    const fixture = TestBed.createComponent(CatalogComponent);
    const component = fixture.componentInstance;
    fixture.detectChanges();

    httpMock.expectOne('http://localhost:8000/api/v1/categories').flush([
      {
        id: '22222222-2222-2222-2222-222222222222',
        name: 'Golosinas',
        created_at: '2026-12-23T12:00:00Z',
      },
    ]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([]);

    component.openNewProductForm();
    component.productForm.patchValue({
      code: '101',
      name: 'Alfajor Triple',
      initial_stock: 24,
      cost_price_1: 835,
      cost_price_2: 810,
      margin_percent: 30,
    });

    // Autocalculo inicial
    component.onPricingInputsChanged();
    expect(component.suggestedPrice()).toBe(1085.5);
    expect(component.productForm.controls.sale_price.value).toBe(1085.5);

    // El socio redondea manualmente a $1100
    component.productForm.controls.sale_price.setValue(1100);
    component.onSaveProduct();

    const saveReq = httpMock.expectOne('http://localhost:8000/api/v1/products');
    expect(saveReq.request.method).toBe('POST');
    expect(saveReq.request.body.cost_price_1).toBe(835);
    expect(saveReq.request.body.cost_price_2).toBe(810);
    expect(saveReq.request.body.sale_price).toBe(1100);
    saveReq.flush({
      id: '33333333-3333-3333-3333-333333333333',
      code: '101',
      name: 'Alfajor Triple',
      category_id: '22222222-2222-2222-2222-222222222222',
      category_name: 'Golosinas',
      current_stock: 24,
      cost_price_1: '835.00',
      cost_price_2: '810.00',
      margin_percent: '30.00',
      suggested_sale_price: '1085.50',
      sale_price: '1100.00',
      is_active: true,
      created_at: '2026-12-23T12:00:00Z',
    });

    // Refresca tabla tras guardar
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([]);
  });

  it('allows saving a product providing ONLY its name (auto ID and optional category)', () => {
    const fixture = TestBed.createComponent(CatalogComponent);
    const component = fixture.componentInstance;
    fixture.detectChanges();

    httpMock.expectOne('http://localhost:8000/api/v1/categories').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([]);

    component.openNewProductForm();
    expect(component.productForm.invalid).toBe(true);

    // Cargamos unicamente el nombre; codigo y categoria vacios
    component.productForm.controls.name.setValue('Chicle Menta');
    expect(component.productForm.valid).toBe(true);

    component.onSaveProduct();

    const saveReq = httpMock.expectOne('http://localhost:8000/api/v1/products');
    expect(saveReq.request.body.name).toBe('Chicle Menta');
    expect(saveReq.request.body.code).toBeNull();
    expect(saveReq.request.body.category_id).toBeNull();
    saveReq.flush({
      id: '44444444-4444-4444-4444-444444444444',
      code: '1',
      name: 'Chicle Menta',
      category_id: null,
      category_name: 'Sin categoría',
      current_stock: 0,
      cost_price_1: '0.00',
      cost_price_2: null,
      margin_percent: '30.00',
      suggested_sale_price: '0.00',
      sale_price: '0.00',
      is_active: true,
      created_at: '2026-12-23T12:00:00Z',
    });

    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([
      {
        id: '44444444-4444-4444-4444-444444444444',
        code: '1',
        name: 'Chicle Menta',
        category_id: null,
        category_name: 'Sin categoría',
        current_stock: 0,
        cost_price_1: '0.00',
        cost_price_2: null,
        margin_percent: '30.00',
        suggested_sale_price: '0.00',
        sale_price: '0.00',
        is_active: true,
        created_at: '2026-12-23T12:00:00Z',
      },
    ]);

    // Importación estilo Odoo y eliminación por lote
    component.importFromBase64('odoo.csv', btoa('Nombre\nAgua oxigenada'));
    const impReq = httpMock.expectOne('http://localhost:8000/api/v1/products/import');
    expect(impReq.request.body.filename).toBe('odoo.csv');
    impReq.flush({
      created_count: 1,
      updated_count: 0,
      categories_created_count: 0,
      warnings: [],
    });
    httpMock.expectOne('http://localhost:8000/api/v1/categories').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([
      {
        id: '44444444-4444-4444-4444-444444444444',
        code: '1',
        name: 'Chicle Menta',
        category_id: null,
        category_name: 'Sin categoría',
        current_stock: 0,
        cost_price_1: '0.00',
        cost_price_2: null,
        margin_percent: '30.00',
        suggested_sale_price: '0.00',
        sale_price: '0.00',
        is_active: true,
        created_at: '2026-12-23T12:00:00Z',
      },
    ]);

    component.toggleSelectAll();
    component.onBatchDeleteSelected();
    const delReq = httpMock.expectOne('http://localhost:8000/api/v1/products/batch/delete');
    expect(delReq.request.body.product_ids).toEqual(['44444444-4444-4444-4444-444444444444']);
    delReq.flush({ deleted_count: 1, skipped_in_use: [] });
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([]);
  });
});
