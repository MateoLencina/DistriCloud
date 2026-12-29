import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { ContactsComponent } from './contacts.component';

describe('ContactsComponent (Directorio 360°, Extracto FIFO y Notas de Crédito)', () => {
  let httpMock: HttpTestingController;

  const sampleCustomerItem = {
    party_id: 'cust-1',
    party_type: 'CUSTOMER' as const,
    name: 'Kiosco San Martín',
    city: 'Concepción del Uruguay',
    address: '9 de Julio 850',
    phone: '3442-555111',
    email: null,
    tax_id: '20-30111222-3',
    tax_condition: 'MONOTRIBUTO' as const,
    orders_count: 2,
    open_orders_count: 2,
    total_billed: '15000.00',
    total_paid: '0.00',
    total_credited: '0.00',
    pending_debt: '15000.00',
    credit_in_favor: '0.00',
    net_balance: '15000.00',
    last_activity_at: '2026-12-29T14:00:00Z',
  };

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ContactsComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('loads 360 directory, opens chronological statement, simulates & posts FIFO payment, and emits credit note', () => {
    const fixture = TestBed.createComponent(ContactsComponent);
    const comp = fixture.componentInstance;
    fixture.detectChanges();

    const dirReqs = httpMock.match(
      (r) => r.url === 'http://localhost:8000/api/v1/accounts/contacts',
    );
    expect(dirReqs.length).toBe(2);
    for (const req of dirReqs) {
      req.flush({
        total_receivable: '15000.00',
        total_payable: '0.00',
        customers_with_debt_count: 1,
        suppliers_with_debt_count: 0,
        credit_notes_count: 0,
        items: [sampleCustomerItem],
      });
    }

    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([
      {
        id: 'acc-1',
        name: 'Caja Efectivo',
        account_type: 'CASH',
        current_balance: '50000.00',
        is_active: true,
        created_at: '2026-12-29T10:00:00Z',
      },
    ]);

    httpMock.expectOne('http://localhost:8000/api/v1/products').flush([
      {
        id: 'prod-1',
        code: '201',
        name: 'Yerba Mate 1kg',
        category_id: null,
        category_name: 'Sin categoría',
        current_stock: 25,
        cost_price_1: '2000.00',
        cost_price_2: null,
        margin_percent: '50.00',
        suggested_sale_price: '3000.00',
        sale_price: '3000.00',
        is_active: true,
        created_at: '2026-12-29T10:00:00Z',
      },
    ]);

    fixture.detectChanges();
    expect((fixture.nativeElement as HTMLElement).textContent).toContain('Kiosco San Martín');

    // 1. Abrir Extracto Cronológico
    comp.openStatement(sampleCustomerItem);
    const stmtMock = {
      company_name: 'DistriCloud',
      party_id: 'cust-1',
      party_type: 'CUSTOMER' as const,
      party_name: 'Kiosco San Martín',
      tax_id: '20-30111222-3',
      tax_condition: 'MONOTRIBUTO' as const,
      city: 'Concepción del Uruguay',
      address: '9 de Julio 850',
      phone: '3442-555111',
      email: null,
      start_date: null,
      end_date: null,
      opening_balance: '0.00',
      total_debit: '15000.00',
      total_credit: '0.00',
      closing_balance: '15000.00',
      orders_count: 2,
      open_orders_count: 2,
      recent_orders: [
        {
          order_id: 'ord-1',
          order_number: 'PV-00001',
          created_at: '2026-12-28T10:00:00Z',
          delivery_status: 'DELIVERED' as const,
          payment_status: 'PENDING' as const,
          total_amount: '6000.00',
          paid_amount: '0.00',
          remaining_amount: '6000.00',
          lines: [
            {
              product_id: 'prod-1',
              product_code: '201',
              product_name: 'Yerba Mate 1kg',
              quantity: 2,
              unit_amount: '3000.00',
            },
          ],
        },
        {
          order_id: 'ord-2',
          order_number: 'PV-00002',
          created_at: '2026-12-29T10:00:00Z',
          delivery_status: 'DELIVERED' as const,
          payment_status: 'PENDING' as const,
          total_amount: '9000.00',
          paid_amount: '0.00',
          remaining_amount: '9000.00',
          lines: [],
        },
      ],
      entries: [
        {
          occurred_at: '2026-12-28T10:00:00Z',
          entry_type: 'ORDER' as const,
          reference: 'PV-00001',
          description: 'Pedido de Venta PV-00001',
          debit: '6000.00',
          credit: '0.00',
          running_balance: '6000.00',
        },
      ],
    };

    httpMock
      .expectOne('http://localhost:8000/api/v1/accounts/customers/cust-1/statement')
      .flush(stmtMock);

    // 2. Simular y confirmar Cobro FIFO de $8.000
    comp.openFifoModalFromStatement(stmtMock);
    comp.fifoAmount.set(8000);
    const sim = comp.fifoSimulation();
    expect(sim.slices.length).toBe(2);
    expect(sim.slices[0].remaining_after).toBe(0);
    expect(sim.slices[1].remaining_after).toBe(7000);

    comp.submitFifoPayment();
    httpMock
      .expectOne('http://localhost:8000/api/v1/accounts/customers/cust-1/fifo-payment')
      .flush({
        party_id: 'cust-1',
        party_type: 'CUSTOMER',
        party_name: 'Kiosco San Martín',
        total_amount: '8000.00',
        applied_to_orders_amount: '8000.00',
        advance_credit_amount: '0.00',
        allocations: [
          {
            order_id: 'ord-1',
            order_number: 'PV-00001',
            applied_amount: '6000.00',
            remaining_after: '0.00',
            payment_status_after: 'PAID',
          },
          {
            order_id: 'ord-2',
            order_number: 'PV-00002',
            applied_amount: '2000.00',
            remaining_after: '7000.00',
            payment_status_after: 'PARTIAL',
          },
        ],
      });

    for (const r of httpMock.match(
      (req) => req.url === 'http://localhost:8000/api/v1/accounts/contacts',
    )) {
      r.flush({
        total_receivable: '7000.00',
        total_payable: '0.00',
        customers_with_debt_count: 1,
        suppliers_with_debt_count: 0,
        credit_notes_count: 0,
        items: [{ ...sampleCustomerItem, pending_debt: '7000.00', net_balance: '7000.00' }],
      });
    }
    httpMock
      .expectOne('http://localhost:8000/api/v1/accounts/customers/cust-1/statement')
      .flush({ ...stmtMock, closing_balance: '7000.00' });

    // 3. Emitir Nota de Crédito vinculada a PV-00001
    comp.openNewCreditNoteModal({ partyId: 'cust-1', partyType: 'CUSTOMER' });
    httpMock
      .expectOne('http://localhost:8000/api/v1/accounts/customers/cust-1/statement')
      .flush(stmtMock);
    comp.onRelatedOrderChange('ord-1');
    expect(comp.cnDraftTotal()).toBe(6000);

    comp.submitCreditNote();
    httpMock.expectOne('http://localhost:8000/api/v1/accounts/credit-notes').flush({
      id: 'cn-1',
      credit_note_number: 'NCV-00001',
      order_type: 'SALE',
      customer_id: 'cust-1',
      supplier_id: null,
      party_name: 'Kiosco San Martín',
      sale_order_id: 'ord-1',
      purchase_order_id: null,
      related_order_number: 'PV-00001',
      settlement_mode: 'ACCOUNT_CREDIT',
      restock_items: true,
      total_amount: '6000.00',
      applied_to_debt_amount: '6000.00',
      cash_refund_amount: '0.00',
      unapplied_credit_amount: '0.00',
      reason: null,
      created_at: '2026-12-29T15:00:00Z',
      lines: [],
    });

    for (const r of httpMock.match(
      (req) => req.url === 'http://localhost:8000/api/v1/accounts/contacts',
    )) {
      r.flush(EMPTY_OVERVIEW_FOR_TEST);
    }
    httpMock
      .expectOne('http://localhost:8000/api/v1/accounts/customers/cust-1/statement')
      .flush({ ...stmtMock, closing_balance: '1000.00' });

    expect(comp.feedback()?.isError).toBe(false);
    expect(comp.feedback()?.text).toContain('NCV-00001');
  });
});

const EMPTY_OVERVIEW_FOR_TEST = {
  total_receivable: '1000.00',
  total_payable: '0.00',
  customers_with_debt_count: 1,
  suppliers_with_debt_count: 0,
  credit_notes_count: 1,
  items: [],
};
