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

  it('supports Odoo stock badge, 3-tier discounts, multi-selection batch actions, grouping and multi-invoice print', () => {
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
    httpMock.expectOne('http://localhost:8000/api/v1/promotions?only_active=true').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/sale-orders').flush([]);

    component.openNewOrderForm();
    expect(component.draftLines()[0].product_id).toBe('');
    component.onLineProductSelected(0, component.products()[0]);
    component.updateLineField(0, 'quantity', 8);
    component.updateLineField(0, 'discount_percent', 10);
    component.globalDiscountPercent.set(5);
    component.globalDiscountAmount.set(60);
    fixture.detectChanges();

    expect(component.draftSubtotal()).toBe(7200);
    expect(component.draftGlobalDiscount()).toBe(420);
    expect(component.draftTotal()).toBe(6780);
    // Margen sobre Precio de Venta: (6780 - 4800) / 6780 = 29.2%
    expect(component.draftMarginPercent()).toBe(29.2);

    const footerText =
      (fixture.nativeElement as HTMLElement).querySelector('.order-footer')?.textContent ?? '';
    expect(footerText).toContain('Margen 29.2%');

    const badge = (fixture.nativeElement as HTMLElement).querySelector('.stock-icon');
    expect(badge?.classList.contains('insufficient')).toBe(true);

    component.onSubmitOrder('DRAFT');
    const createReq = httpMock.expectOne('http://localhost:8000/api/v1/sale-orders');
    expect(createReq.request.body.initial_status).toBe('DRAFT');

    const order1 = {
      id: 'so1',
      order_number: 'S00001',
      customer_id: 'c1',
      customer_name: 'Kiosco El Sol',
      delivery_status: 'DRAFT' as const,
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
      created_at: '2026-12-26T12:00:00Z',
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
    const order2 = {
      ...order1,
      id: 'so2',
      order_number: 'S00002',
      customer_name: 'Kiosco Plaza',
    };
    createReq.flush(order1);

    httpMock.expectOne('http://localhost:8000/api/v1/sale-orders').flush([order1, order2]);
    httpMock.expectOne('http://localhost:8000/api/v1/customers').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([]);

    // Probar agrupación por cliente
    component.groupBy.set('COUNTERPARTY');
    expect(component.orderGroups().length).toBe(2);

    // Seleccionar ambos pedidos e imprimir múltiples facturas a la vez
    component.toggleSelectAll();
    component.onBatchPrint();
    fixture.detectChanges();

    const text = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(text).toContain('Imprimir / PDF (2)');
    expect(text).toContain('S00001');
    expect(text).toContain('S00002');
    // El porcentaje de margen ni la marca DistriCloud aparecen en la hoja minimalista del cliente
    const printedSheetText =
      (fixture.nativeElement as HTMLElement).querySelector('.invoice-sheet')?.textContent ?? '';
    expect(printedSheetText).not.toContain('Margen ');
    expect(printedSheetText).not.toContain('DistriCloud');
    expect(printedSheetText).toContain('[10] Alfajor Triple');

    // Cobro masivo de ambos pedidos
    component.batchCashAccountId = 'a1';
    component.onBatchPay();
    const batchPay = httpMock.expectOne('http://localhost:8000/api/v1/sale-orders/batch/payments');
    expect(batchPay.request.body.order_ids).toEqual(['so1', 'so2']);
    expect(batchPay.request.body.cash_account_id).toBe('a1');
    batchPay.flush({ processed_count: 2, orders: [] });
    httpMock.expectOne('http://localhost:8000/api/v1/sale-orders').flush([order1]);
    httpMock.expectOne('http://localhost:8000/api/v1/customers').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([]);

    // Cancelar un pedido lo quita de inmediato del panel
    component.onCancelOrder(order1);
    const cancelReq = httpMock.expectOne('http://localhost:8000/api/v1/sale-orders/so1/cancel');
    cancelReq.flush({ ...order1, delivery_status: 'CANCELLED', remaining_amount: '0.00' });
    expect(component.orders().length).toBe(0);
    httpMock.expectOne('http://localhost:8000/api/v1/sale-orders').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/customers').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([]);
  });

  it('authorizes a fiscal invoice in ARCA and renders the CAE and SVG QR code in the invoice viewer', () => {
    const fixture = TestBed.createComponent(SalesComponent);
    const component = fixture.componentInstance;
    fixture.detectChanges();

    httpMock.expectOne('http://localhost:8000/api/v1/customers').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/promotions?only_active=true').flush([]);

    const fiscalOrder = {
      id: 'so-fiscal-1',
      order_number: 'S00010',
      invoice_type: 'FACTURA_C' as const,
      fiscal_voucher_number: null,
      cae: null,
      cae_due_date: null,
      arca_qr_url: null,
      customer_id: 'c1',
      customer_name: 'Kiosco Centro',
      customer_tax_id: '20123456786',
      customer_tax_condition: 'CONSUMIDOR_FINAL' as const,
      delivery_status: 'CONFIRMED' as const,
      payment_status: 'PENDING' as const,
      subtotal_amount: '5000.00',
      global_discount_percent: '0.00',
      global_discount_amount: '0.00',
      discount_amount: '0.00',
      net_amount: '5000.00',
      vat_amount: '0.00',
      total_amount: '5000.00',
      paid_amount: '0.00',
      remaining_amount: '5000.00',
      notes: null,
      created_by_id: 'u1',
      created_at: '2026-12-28T10:00:00Z',
      delivered_at: null,
      lines: [
        {
          id: 'sl-f1',
          product_id: 'p1',
          product_code: '10',
          product_name: 'Alfajor Triple',
          quantity: 5,
          unit_price: '1000.00',
          discount_percent: '0.00',
          unit_cost_snapshot: '600.00',
          vat_rate: '21.00',
          line_total: '5000.00',
        },
      ],
    };
    httpMock.expectOne('http://localhost:8000/api/v1/sale-orders').flush([fiscalOrder]);

    component.openInvoiceViewer(fiscalOrder);
    httpMock.expectOne('http://localhost:8000/api/v1/fiscal-profile').flush({
      id: 'fp1',
      is_fiscal_enabled: true,
      business_name: 'Distribuidora Mateo',
      cuit: '20123456786',
      tax_condition: 'MONOTRIBUTO',
      gross_income_number: '901-123',
      activity_start_date: '2026-01-01',
      fiscal_address: 'Entre Ríos',
      point_of_sale: 3,
      default_vat_rate: '21.00',
      arca_environment: 'SIMULATION',
      has_private_key: false,
      has_certificate: false,
      wsaa_token_valid: false,
      updated_at: '2026-12-28T10:00:00Z',
    });
    fixture.detectChanges();

    component.onAuthorizeArca(fiscalOrder);
    const authReq = httpMock.expectOne(
      'http://localhost:8000/api/v1/sale-orders/so-fiscal-1/authorize-arca',
    );
    expect(authReq.request.method).toBe('POST');
    authReq.flush({
      ...fiscalOrder,
      fiscal_voucher_number: 1,
      cae: '75123456789012',
      cae_due_date: '2027-01-07',
      arca_qr_url: 'https://www.arca.gob.ar/fe/qr/?p=eyJ2ZXIiOjF9',
    });
    fixture.detectChanges();

    const host = fixture.nativeElement as HTMLElement;
    expect(host.textContent).toContain('00003-00000001');
    expect(host.textContent).toContain('75123456789012');
    expect(host.textContent).toContain('Comprobante Autorizado — ARCA');
    expect(host.querySelector('svg.arca-qr')).not.toBeNull();

    // Confirmación antes de eliminar un cliente
    component.requestDeleteCustomer({
      id: 'c-del',
      name: 'Kiosco Temporal',
      address: null,
      phone: null,
      email: null,
      pending_balance: '0.00',
      created_at: '2026-12-28T10:00:00Z',
    });
    fixture.detectChanges();
    expect(host.textContent).toContain('¿Estás seguro de que querés eliminar al cliente');
    (host.querySelector('.btn-confirm-dlg') as HTMLButtonElement).click();
    const delCustReq = httpMock.expectOne('http://localhost:8000/api/v1/customers/c-del');
    expect(delCustReq.request.method).toBe('DELETE');
    delCustReq.flush(null);

    // Editar un pedido guardado (CONFIRMED y sin CAE), presionar Enter para sumar renglón y ordenar tabla
    const editableOrder = {
      ...fiscalOrder,
      id: 'so-edit-1',
      order_number: 'S00011',
      cae: null,
    };
    component.orders.set([fiscalOrder, editableOrder]);
    component.orderSorter.toggle('order_number');
    component.orderSorter.toggle('order_number'); // descendente: S00011 antes que S00010
    expect(component.orderGroups()[0].orders.map((o) => o.order_number)).toEqual([
      'S00011',
      'S00010',
    ]);

    component.openEditOrderForm(editableOrder);
    fixture.detectChanges();
    expect(host.querySelector('.erp-modal-backdrop .order-modal-card')).not.toBeNull();
    expect(component.draftLines().length).toBe(1);

    // Presionar Enter en un renglón agrega y avanza automáticamente al siguiente renglón
    component.advanceToNextLine(0);
    expect(component.draftLines().length).toBe(2);
    component.removeDraftLine(1);
    component.updateLineField(0, 'quantity', 7);

    component.onSubmitOrder('CONFIRMED');
    const putReq = httpMock.expectOne('http://localhost:8000/api/v1/sale-orders/so-edit-1');
    expect(putReq.request.method).toBe('PUT');
    expect(putReq.request.body.lines[0].quantity).toBe(7);
    putReq.flush({ ...editableOrder, total_amount: '7000.00' });
    httpMock.expectOne('http://localhost:8000/api/v1/sale-orders').flush([editableOrder]);
    httpMock.expectOne('http://localhost:8000/api/v1/customers').flush([
      {
        id: 'c1',
        name: 'Kiosco Centro',
        address: null,
        phone: null,
        email: null,
        pending_balance: '5000.00',
        created_at: '2026-12-28T10:00:00Z',
      },
    ]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([
      {
        id: 'a1',
        name: 'Caja (Efectivo)',
        account_type: 'CASH',
        current_balance: '0.00',
        is_active: true,
        created_at: '2026-12-28T10:00:00Z',
      },
    ]);
    fixture.detectChanges();

    // La tabla compacta ya no muestra columnas "Productos" ni "Acciones", y usa menú ⋮
    const thTexts = Array.from(host.querySelectorAll('table.erp-table thead th')).map((th) =>
      (th.textContent ?? '').trim(),
    );
    expect(thTexts.some((t) => t.includes('Productos'))).toBe(false);
    expect(thTexts.some((t) => t.includes('Acciones'))).toBe(false);

    const kebabBtn = host.querySelector('.kebab-btn') as HTMLButtonElement;
    expect(kebabBtn).not.toBeNull();
    kebabBtn.click();
    fixture.detectChanges();
    expect(host.querySelector('.kebab-menu')).not.toBeNull();

    // Al elegir Registrar cobro, precarga por defecto el monto total (5000) y permite pago parcial
    component.openCollectionPanel(editableOrder);
    fixture.detectChanges();
    expect(component.collectionAmount).toBe(5000);
    component.collectionAmount = 2000;
    component.onSubmitCollection();
    const payReq = httpMock.expectOne(
      'http://localhost:8000/api/v1/sale-orders/so-edit-1/payments',
    );
    expect(payReq.request.body.amount).toBe(2000);
    payReq.flush({ ...editableOrder, paid_amount: '2000.00', remaining_amount: '3000.00' });
    httpMock.expectOne('http://localhost:8000/api/v1/sale-orders').flush([editableOrder]);
    httpMock.expectOne('http://localhost:8000/api/v1/customers').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([]);

    // Eliminar pedido confirmado/entregado pide confirmación y no devuelve stock
    component.requestDeleteOrder(editableOrder);
    fixture.detectChanges();
    expect(host.textContent).toContain('No se devolverá ni modificará el stock');
    (host.querySelector('.btn-confirm-dlg') as HTMLButtonElement).click();
    const delOrderReq = httpMock.expectOne('http://localhost:8000/api/v1/sale-orders/so-edit-1');
    expect(delOrderReq.request.method).toBe('DELETE');
    delOrderReq.flush(null);
    expect(component.orders().length).toBe(0);
    httpMock.expectOne('http://localhost:8000/api/v1/customers').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([]);
  });

  it('applies temporary price, bulk pack price and invoice threshold discount automatically', () => {
    const fixture = TestBed.createComponent(SalesComponent);
    const component = fixture.componentInstance;
    fixture.detectChanges();

    httpMock.expectOne('http://localhost:8000/api/v1/customers').flush([
      {
        id: 'c1',
        name: 'Kiosco Norte',
        address: null,
        phone: null,
        email: null,
        pending_balance: '0.00',
        created_at: '2026-12-29T10:00:00Z',
      },
    ]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([
      {
        id: 'p1',
        code: '100',
        name: 'Producto A',
        category_id: null,
        category_name: 'General',
        current_stock: 40,
        cost_price_1: '650.00',
        cost_price_2: null,
        margin_percent: '30.00',
        suggested_sale_price: '845.00',
        sale_price: '1000.00',
        is_active: true,
        created_at: '2026-12-29T10:00:00Z',
      },
    ]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/promotions?only_active=true').flush([
      {
        id: 'pr-temp',
        name: 'Oferta Semanal',
        promotion_type: 'TEMPORARY_PRICE',
        status: 'ACTIVE',
        is_active: true,
        start_date: '2020-01-01',
        end_date: '2099-12-31',
        product_id: 'p1',
        product_code: '100',
        product_name: 'Producto A',
        product_base_price: '1000.00',
        category_id: null,
        category_name: null,
        promo_price: '900.00',
        min_quantity: null,
        pack_price: null,
        pay_quantity: null,
        discount_percent: null,
        threshold_amount: null,
        notes: null,
        created_at: '2026-12-29T10:00:00Z',
      },
      {
        id: 'pr-bulk',
        name: 'Bulto x10',
        promotion_type: 'BULK_PRICE',
        status: 'ACTIVE',
        is_active: true,
        start_date: '2020-01-01',
        end_date: null,
        product_id: 'p1',
        product_code: '100',
        product_name: 'Producto A',
        product_base_price: '1000.00',
        category_id: null,
        category_name: null,
        promo_price: null,
        min_quantity: 10,
        pack_price: '8000.00',
        pay_quantity: null,
        discount_percent: null,
        threshold_amount: null,
        notes: null,
        created_at: '2026-12-29T10:00:00Z',
      },
      {
        id: 'pr-thresh',
        name: '5% OFF Factura > $7.500',
        promotion_type: 'ORDER_THRESHOLD_DISCOUNT',
        status: 'ACTIVE',
        is_active: true,
        start_date: '2020-01-01',
        end_date: null,
        product_id: null,
        product_code: null,
        product_name: null,
        product_base_price: null,
        category_id: null,
        category_name: null,
        promo_price: null,
        min_quantity: null,
        pack_price: null,
        pay_quantity: null,
        discount_percent: '5.00',
        threshold_amount: '7500.00',
        notes: null,
        created_at: '2026-12-29T10:00:00Z',
      },
    ]);
    httpMock.expectOne('http://localhost:8000/api/v1/sale-orders').flush([]);

    component.openNewOrderForm();
    fixture.detectChanges();

    // Encabezados limpios: "Producto" y "Cantidad"
    const headers = Array.from(
      (fixture.nativeElement as HTMLElement).querySelectorAll('.lines-table thead th'),
    ).map((th) => (th.textContent ?? '').trim());
    expect(headers[0]).toBe('Producto');
    expect(headers[1]).toBe('Cantidad');

    // Con 1 u., aplica oferta temporal $900
    component.onLineProductSelected(0, component.products()[0]);
    expect(component.draftLines()[0].unit_price).toBe(900);
    expect(component.globalDiscountPercent()).toBe(0);

    // Al subir a 10 u., aplica oferta por bulto ($8.000 -> $800 c/u) y como supera $7.500 agrega una línea de promo editable (-$400)
    component.updateLineField(0, 'quantity', 10);
    expect(component.draftLines()[0].unit_price).toBe(800);
    expect(component.draftLines().length).toBe(2);
    expect(component.draftLines()[1].is_promo_line).toBe(true);
    expect(component.draftLines()[1].unit_price).toBe(-400);
    expect(component.draftSubtotal()).toBe(7600);
    expect(component.draftTotal()).toBe(7600);

    // El usuario puede quitar esa línea de promoción si no aplica a este cliente, y reactivarla con 1 clic
    component.removeDraftLine(1);
    expect(component.draftLines().length).toBe(1);
    expect(component.draftTotal()).toBe(8000);
    expect(component.dismissedThresholdPromo()?.id).toBe('pr-thresh');

    component.reapplyThresholdPromo();
    expect(component.draftLines().length).toBe(2);
    expect(component.draftTotal()).toBe(7600);

    // Alta de cliente con Ciudad e Importación de clientes (#46)
    component.openNewCustomerForm();
    component.customerName = 'Kiosco Colón';
    component.customerCity = 'Colón';
    component.onCreateCustomer();
    const custCreateReq = httpMock.expectOne('http://localhost:8000/api/v1/customers');
    expect(custCreateReq.request.body.city).toBe('Colón');
    custCreateReq.flush({
      id: 'c2',
      name: 'Kiosco Colón',
      city: 'Colón',
      address: null,
      phone: null,
      email: null,
      pending_balance: '0.00',
      created_at: '2026-12-29T12:00:00Z',
    });

    component.importCustomersFromBase64('clientes.csv', 'Tm9tYnJlLENpdWRhZA==');
    const impCustReq = httpMock.expectOne('http://localhost:8000/api/v1/customers/import');
    expect(impCustReq.request.method).toBe('POST');
    impCustReq.flush({ created_count: 1, updated_count: 0, skipped_count: 0, warnings: [] });
    httpMock.expectOne('http://localhost:8000/api/v1/customers').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([]);
  });
});
