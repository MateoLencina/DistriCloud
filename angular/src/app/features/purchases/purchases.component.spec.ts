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

  it('creates purchase orders, selects multiple via checkbox, confirms/delivers/pays/prints in batch', () => {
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
    expect(component.draftLines()[0].product_id).toBe('');
    component.onLineProductSelected(0, component.products()[0]);
    expect(component.draftLines()[0].unit_cost).toBe(700);
    component.updateLineField(0, 'quantity', 10);
    expect(component.draftTotal()).toBe(7000);
    // Margen sobre Precio de Venta: (9000 - 7000) / 9000 = 22.2%
    expect(component.draftMarginPercent()).toBe(22.2);

    // Verificar cálculo de costo unitario neto con descuento y selección de Costo 2 (#56)
    component.updateLineField(0, 'discount_percent', 10);
    expect(component.effectiveLineUnitCost(component.draftLines()[0])).toBe(630);
    component.updateLineField(0, 'discount_percent', 0);
    component.costUpdateTarget = 'COST_2';

    fixture.detectChanges();
    expect(
      (fixture.nativeElement as HTMLElement).querySelector('.order-footer')?.textContent,
    ).toContain('Margen 22.2%');

    component.onSubmitOrder('DRAFT');
    const createReq = httpMock.expectOne('http://localhost:8000/api/v1/purchase-orders');
    expect(createReq.request.method).toBe('POST');
    expect(createReq.request.body.initial_status).toBe('DRAFT');
    expect(createReq.request.body.cost_update_target).toBe('COST_2');

    const order1 = {
      id: 'o1',
      order_number: 'P00001',
      supplier_id: 's1',
      supplier_name: 'Arcor',
      delivery_status: 'DRAFT' as const,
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
    const order2 = { ...order1, id: 'o2', order_number: 'P00002' };
    const cancelledOld = {
      ...order1,
      id: 'o0',
      order_number: 'P00000',
      delivery_status: 'CANCELLED' as const,
    };
    createReq.flush(order1);

    // Aunque llegara un pedido cancelado, el panel lo oculta automáticamente
    httpMock
      .expectOne('http://localhost:8000/api/v1/purchase-orders')
      .flush([order1, order2, cancelledOld]);
    httpMock.expectOne('http://localhost:8000/api/v1/suppliers').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([]);

    expect(component.orders().map((o) => o.id)).toEqual(['o1', 'o2']);

    // Seleccionar todos con el checkbox general e imprimir ambos
    component.toggleSelectAll();
    expect(component.selectedIds()).toEqual(['o1', 'o2']);
    expect(component.canBatchConfirm()).toBe(true);
    expect(component.canBatchDeliver()).toBe(true);
    expect(component.selectedPendingTotal()).toBe(14000);

    component.onBatchPrint();
    expect(component.selectedInvoices().length).toBe(2);
    expect(component.selectedInvoices()[0].order_number).toBe('P00001');

    // Confirmar en lote
    component.onBatchConfirm();
    const batchConf = httpMock.expectOne(
      'http://localhost:8000/api/v1/purchase-orders/batch/confirm',
    );
    expect(batchConf.request.body.order_ids).toEqual(['o1', 'o2']);
    batchConf.flush({ processed_count: 2, orders: [] });
    httpMock
      .expectOne('http://localhost:8000/api/v1/purchase-orders')
      .flush([
        { ...order1, delivery_status: 'CONFIRMED' },
        { ...order2, delivery_status: 'CONFIRMED' },
      ]);

    // Entregar en lote (+Stock)
    component.toggleSelectAll();
    component.onBatchDeliver();
    const batchDeliv = httpMock.expectOne(
      'http://localhost:8000/api/v1/purchase-orders/batch/deliver',
    );
    expect(batchDeliv.request.body.order_ids).toEqual(['o1', 'o2']);
    batchDeliv.flush({ processed_count: 2, orders: [] });
    httpMock.expectOne('http://localhost:8000/api/v1/purchase-orders').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/suppliers').flush([
      { id: 's1', name: 'Arcor', created_at: '2026-12-24T12:00:00Z' },
    ]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([]);

    // Confirmación antes de eliminar un proveedor
    component.requestDeleteSupplier(component.suppliers()[0]);
    fixture.detectChanges();
    const host = fixture.nativeElement as HTMLElement;
    expect(host.textContent).toContain('¿Estás seguro de que querés eliminar al proveedor');
    (host.querySelector('.btn-confirm-dlg') as HTMLButtonElement).click();
    const delSupReq = httpMock.expectOne('http://localhost:8000/api/v1/suppliers/s1');
    expect(delSupReq.request.method).toBe('DELETE');
    delSupReq.flush(null);
    expect(component.suppliers().length).toBe(0);

    // Editar pedido de compra en estado DRAFT/CONFIRMED en modal y avanzar de renglón con Enter
    component.suppliers.set([{ id: 's1', name: 'Arcor', created_at: '2026-12-24T12:00:00Z' }]);
    component.openEditOrderForm(order1);
    fixture.detectChanges();
    expect(host.querySelector('.erp-modal-backdrop .order-modal-card')).not.toBeNull();
    component.advanceToNextLine(0);
    expect(component.draftLines().length).toBe(2);
    component.removeDraftLine(1);
    component.updateLineField(0, 'quantity', 12);

    component.onSubmitOrder('DRAFT');
    const putPurchaseReq = httpMock.expectOne('http://localhost:8000/api/v1/purchase-orders/o1');
    expect(putPurchaseReq.request.method).toBe('PUT');
    expect(putPurchaseReq.request.body.lines[0].quantity).toBe(12);
    putPurchaseReq.flush({ ...order1, total_amount: '8400.00' });
    httpMock.expectOne('http://localhost:8000/api/v1/purchase-orders').flush([order1]);
    httpMock.expectOne('http://localhost:8000/api/v1/suppliers').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([]);

    // Eliminar pedido de compra pide confirmación y no revierte stock
    component.requestDeleteOrder(order1);
    fixture.detectChanges();
    expect(host.textContent).toContain('No se devolverá ni modificará el stock');
    (host.querySelector('.btn-confirm-dlg') as HTMLButtonElement).click();
    const delPurchaseReq = httpMock.expectOne('http://localhost:8000/api/v1/purchase-orders/o1');
    expect(delPurchaseReq.request.method).toBe('DELETE');
    delPurchaseReq.flush(null);
    expect(component.orders().length).toBe(0);

    // Alta de proveedor con Ciudad e Importación de proveedores (#46)
    component.openNewSupplierForm();
    component.newSupplierName = 'Molinos';
    component.newSupplierCity = 'Victoria';
    component.onCreateSupplier();
    const supCreateReq = httpMock.expectOne('http://localhost:8000/api/v1/suppliers');
    expect(supCreateReq.request.body.city).toBe('Victoria');
    supCreateReq.flush({
      id: 's2',
      name: 'Molinos',
      city: 'Victoria',
      created_at: '2026-12-29T12:00:00Z',
    });

    component.importSuppliersFromBase64('proveedores.csv', 'UHJvdmVlZG9yLENpdWRhZA==');
    const impSupReq = httpMock.expectOne('http://localhost:8000/api/v1/suppliers/import');
    expect(impSupReq.request.method).toBe('POST');
    impSupReq.flush({ created_count: 1, updated_count: 0, skipped_count: 0, warnings: [] });
    httpMock.expectOne('http://localhost:8000/api/v1/suppliers').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([]);
  });
});
