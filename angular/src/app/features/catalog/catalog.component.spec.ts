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

  it('sorts products interactively when clicking any column header (asc/desc, natural code order, nulls last on Costo 2)', () => {
    const fixture = TestBed.createComponent(CatalogComponent);
    const component = fixture.componentInstance;
    fixture.detectChanges();

    httpMock.expectOne('http://localhost:8000/api/v1/categories').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([
      {
        id: 'p10',
        code: '10',
        name: 'Yerba Mate 500g',
        category_id: 'c1',
        category_name: 'Almacén',
        current_stock: 5,
        cost_price_1: '1800.00',
        cost_price_2: null,
        margin_percent: '25.00',
        suggested_sale_price: '2250.00',
        sale_price: '2300.00',
        is_active: true,
        created_at: '2026-12-28T10:00:00Z',
      },
      {
        id: 'p2',
        code: '2',
        name: 'Alfajor Simple',
        category_id: 'c2',
        category_name: 'Golosinas',
        current_stock: 30,
        cost_price_1: '500.00',
        cost_price_2: '480.00',
        margin_percent: '40.00',
        suggested_sale_price: '700.00',
        sale_price: '700.00',
        is_active: true,
        created_at: '2026-12-28T10:00:00Z',
      },
      {
        id: 'p1',
        code: '1',
        name: 'Bebida Cola 500ml',
        category_id: 'c3',
        category_name: 'Bebidas',
        current_stock: -2,
        cost_price_1: '900.00',
        cost_price_2: '950.00',
        margin_percent: '30.00',
        suggested_sale_price: '1170.00',
        sale_price: '1200.00',
        is_active: true,
        created_at: '2026-12-28T10:00:00Z',
      },
    ]);
    fixture.detectChanges();

    // Clic en columna Código -> ascendente natural ('1', '2', '10')
    const headers = Array.from(
      (fixture.nativeElement as HTMLElement).querySelectorAll<HTMLButtonElement>('.sort-btn'),
    );
    const codeBtn = headers.find((b) => b.textContent?.includes('Código'))!;
    codeBtn.click();
    fixture.detectChanges();
    expect(component.sortedProducts().map((p) => p.code)).toEqual(['1', '2', '10']);

    // Segundo clic en Código -> descendente ('10', '2', '1')
    codeBtn.click();
    fixture.detectChanges();
    expect(component.sortedProducts().map((p) => p.code)).toEqual(['10', '2', '1']);

    // Clic en Disponible -> ascendente (-2, 5, 30)
    const stockBtn = headers.find((b) => b.textContent?.includes('Disponible'))!;
    stockBtn.click();
    fixture.detectChanges();
    expect(component.sortedProducts().map((p) => p.current_stock)).toEqual([-2, 5, 30]);

    // Clic en Costo 2 -> ascendente manteniendo los productos sin Costo 2 (null) al final
    const cost2Btn = headers.find((b) => b.textContent?.includes('Costo 2'))!;
    cost2Btn.click();
    fixture.detectChanges();
    expect(component.sortedProducts().map((p) => p.id)).toEqual(['p2', 'p1', 'p10']);

    // Segundo clic en Costo 2 -> descendente, pero null sigue al final
    cost2Btn.click();
    fixture.detectChanges();
    expect(component.sortedProducts().map((p) => p.id)).toEqual(['p1', 'p2', 'p10']);

    // Al tocar Eliminar en un producto aparece el cartel de confirmación (Sí / No) antes de borrar
    component.requestDeleteProduct(component.sortedProducts()[0]);
    fixture.detectChanges();
    const host = fixture.nativeElement as HTMLElement;
    expect(host.textContent).toContain('¿Estás seguro de que querés eliminar este producto');

    // Elegir "No" cierra el cartel sin disparar ningún DELETE HTTP
    (host.querySelector('.btn-cancel-dlg') as HTMLButtonElement).click();
    fixture.detectChanges();
    expect(component.pendingConfirmation()).toBeNull();

    // Tocar Eliminar de nuevo y confirmar con "Sí, eliminar" dispara el DELETE HTTP
    component.requestDeleteProduct(component.sortedProducts()[0]);
    fixture.detectChanges();
    (host.querySelector('.btn-confirm-dlg') as HTMLButtonElement).click();
    const delProdReq = httpMock.expectOne('http://localhost:8000/api/v1/products/p1');
    expect(delProdReq.request.method).toBe('DELETE');
    delProdReq.flush(null);
    expect(component.products().length).toBe(2);

    // Al tocar Editar en un producto se abre una ventana emergente modal (sin mover scroll)
    component.openEditProductForm(component.sortedProducts()[0]);
    fixture.detectChanges();
    const modal = host.querySelector('.erp-modal-backdrop .erp-modal-card[role="dialog"]');
    expect(modal).not.toBeNull();
    expect(modal?.textContent).toContain('Editar Producto');

    // Presionar Escape cierra la ventana modal de edición
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    fixture.detectChanges();
    expect(component.showProductForm()).toBe(false);
    expect(host.querySelector('.erp-modal-backdrop')).toBeNull();
  });
});
