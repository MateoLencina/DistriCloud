import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { AgendaComponent } from './agenda.component';

describe('AgendaComponent (Vencimientos, Cheques y Tareas Operativas)', () => {
  let httpMock: HttpTestingController;

  const sampleOverview = {
    reference_day: '2027-01-01',
    overdue_count: 1,
    today_count: 0,
    upcoming_7d_count: 1,
    completed_count: 0,
    pending_total_amount: '180000.00',
    overdue_total_amount: '150000.00',
    items: [
      {
        id: 'ag-1',
        title: 'Cubrir eCheq #4821',
        kind: 'CHECK' as const,
        due_date: '2026-12-31',
        urgency: 'OVERDUE' as const,
        days_until_due: -1,
        amount: '150000.00',
        customer_id: null,
        customer_name: null,
        supplier_id: 'sup-1',
        supplier_name: 'Mayorista Sur',
        notes: 'Banco Nación',
        is_completed: false,
        completed_at: null,
        created_at: '2026-12-28T10:00:00Z',
      },
      {
        id: 'ag-2',
        title: 'Pagar alquiler depósito',
        kind: 'TAX_SERVICE' as const,
        due_date: '2027-01-05',
        urgency: 'UPCOMING' as const,
        days_until_due: 4,
        amount: '30000.00',
        customer_id: null,
        customer_name: null,
        supplier_id: null,
        supplier_name: null,
        notes: null,
        is_completed: false,
        completed_at: null,
        created_at: '2026-12-30T10:00:00Z',
      },
    ],
  };

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AgendaComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('displays overdue/upcoming KPIs, creates new agenda item, and marks item completed', () => {
    const fixture = TestBed.createComponent(AgendaComponent);
    const comp = fixture.componentInstance;
    fixture.detectChanges();

    httpMock
      .expectOne('http://localhost:8000/api/v1/agenda?include_completed=true')
      .flush(sampleOverview);
    httpMock.expectOne('http://localhost:8000/api/v1/customers').flush([]);
    httpMock
      .expectOne('http://localhost:8000/api/v1/suppliers')
      .flush([{ id: 'sup-1', name: 'Mayorista Sur', pending_balance: '0.00', created_at: '2026-12-01T00:00:00Z' }]);

    fixture.detectChanges();
    expect((fixture.nativeElement as HTMLElement).textContent).toContain('Cubrir eCheq #4821');
    expect(comp.visibleItems().length).toBe(2);

    // Crear nuevo recordatorio
    comp.openNewForm();
    comp.formTitle = 'Cobrar saldo pendiente';
    comp.formKind = 'COLLECTION';
    comp.formDueDate = '2027-01-02';
    comp.formAmount = 45000;
    comp.submitForm();

    const createReq = httpMock.expectOne('http://localhost:8000/api/v1/agenda');
    expect(createReq.request.body.title).toBe('Cobrar saldo pendiente');
    expect(createReq.request.body.kind).toBe('COLLECTION');
    createReq.flush({
      id: 'ag-3',
      title: 'Cobrar saldo pendiente',
      kind: 'COLLECTION',
      due_date: '2027-01-02',
      urgency: 'UPCOMING',
      days_until_due: 1,
      amount: '45000.00',
      customer_id: null,
      customer_name: null,
      supplier_id: null,
      supplier_name: null,
      notes: null,
      is_completed: false,
      completed_at: null,
      created_at: '2027-01-01T12:00:00Z',
    });

    httpMock
      .expectOne('http://localhost:8000/api/v1/agenda?include_completed=true')
      .flush(sampleOverview);

    // Marcar cheque vencido como completado
    comp.toggleCompleted(sampleOverview.items[0]);
    const patchReq = httpMock.expectOne(
      'http://localhost:8000/api/v1/agenda/ag-1/completion',
    );
    expect(patchReq.request.body).toEqual({ is_completed: true });
    patchReq.flush({ ...sampleOverview.items[0], is_completed: true, urgency: 'COMPLETED' });

    httpMock
      .expectOne('http://localhost:8000/api/v1/agenda?include_completed=true')
      .flush({
        ...sampleOverview,
        overdue_count: 0,
        completed_count: 1,
        items: [
          { ...sampleOverview.items[0], is_completed: true, urgency: 'COMPLETED' },
          sampleOverview.items[1],
        ],
      });

    expect(comp.overview().completed_count).toBe(1);
    expect(comp.visibleItems().length).toBe(1);
  });
});
