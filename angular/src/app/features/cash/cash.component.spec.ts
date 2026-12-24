import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { CashComponent } from './cash.component';

describe('CashComponent', () => {
  let httpMock: HttpTestingController;

  const mockAccounts = [
    {
      id: 'a1',
      name: 'Caja (Efectivo)',
      account_type: 'CASH',
      current_balance: '10000.00',
      is_active: true,
      created_at: '2026-12-24T12:00:00Z',
    },
    {
      id: 'a2',
      name: 'Cuenta 1',
      account_type: 'DIGITAL_WALLET',
      current_balance: '-2500.00',
      is_active: true,
      created_at: '2026-12-24T12:00:00Z',
    },
    {
      id: 'a3',
      name: 'Cuenta 2',
      account_type: 'DIGITAL_WALLET',
      current_balance: '0.00',
      is_active: true,
      created_at: '2026-12-24T12:00:00Z',
    },
  ];

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [CashComponent],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();

    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
  });

  it('renders the 3 accounts, highlights negative balance, and allows renaming Cuenta 1', () => {
    const fixture = TestBed.createComponent(CashComponent);
    const component = fixture.componentInstance;
    fixture.detectChanges();

    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush(mockAccounts);
    httpMock.expectOne('http://localhost:8000/api/v1/expense-categories').flush([
      { id: 'c1', name: 'Combustible', created_at: '2026-12-24T12:00:00Z' },
    ]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-movements').flush([]);

    fixture.detectChanges();
    const text = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(text).toContain('Caja (Efectivo)');
    expect(text).toContain('Cuenta 1');
    expect(text).toContain('Cuenta 2');
    expect(text).toContain('Saldo negativo / A cubrir');
    expect(component.totalBalance()).toBe(7500);

    // Renombrar Cuenta 1 -> MP Mateo
    component.startRename(component.accounts()[1]);
    component.renameDraft = 'MP Mateo';
    component.saveRename('a2');

    const renameReq = httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts/a2');
    expect(renameReq.request.method).toBe('PUT');
    expect(renameReq.request.body).toEqual({ name: 'MP Mateo' });
    renameReq.flush({ ...mockAccounts[1], name: 'MP Mateo' });

    httpMock.expectOne('http://localhost:8000/api/v1/cash-movements').flush([]);
    expect(component.accounts()[1].name).toBe('MP Mateo');
  });
});
