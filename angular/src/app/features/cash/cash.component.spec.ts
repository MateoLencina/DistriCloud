import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { CashComponent } from './cash.component';

describe('CashComponent (Diarios Financieros Dinámicos #52)', () => {
  let httpMock: HttpTestingController;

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

  it('starts clean with 0 accounts, creates/edits/deletes dynamic accounts across 8 types, and highlights negative balance', () => {
    const fixture = TestBed.createComponent(CashComponent);
    const component = fixture.componentInstance;
    fixture.detectChanges();

    // 1. Base nueva arranca con 0 cuentas y muestra estado vacío guiado
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([]);
    httpMock.expectOne('http://localhost:8000/api/v1/expense-categories').flush([
      { id: 'c1', name: 'Combustible', created_at: '2026-12-24T12:00:00Z' },
    ]);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-movements').flush([]);

    fixture.detectChanges();
    expect((fixture.nativeElement as HTMLElement).textContent).toContain(
      'Todavía no configuraste ninguna Caja o Cuenta financiera',
    );
    expect(component.accountTypeOptions.length).toBe(8);

    // 2. Crear cuenta desde modal (Cartera de Cheques) y otra con saldo negativo
    component.openCreateAccountModal();
    component.accountNameDraft = 'Cartera Cheques';
    component.accountTypeDraft = 'CHECKS';
    component.accountDetailsDraft = 'eCheqs mayoristas';
    component.saveAccountModal();

    const createReq = httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts');
    expect(createReq.request.method).toBe('POST');
    expect(createReq.request.body).toEqual({
      name: 'Cartera Cheques',
      account_type: 'CHECKS',
      details: 'eCheqs mayoristas',
    });
    createReq.flush({
      id: 'a1',
      name: 'Cartera Cheques',
      account_type: 'CHECKS',
      details: 'eCheqs mayoristas',
      current_balance: '10000.00',
      is_active: true,
      has_movements: false,
      created_at: '2026-12-29T12:00:00Z',
    });

    // Agregar segunda cuenta con saldo negativo para verificar alerta visual y consolidación
    component.accounts.update((prev) => [
      ...prev,
      {
        id: 'a2',
        name: 'MP Socio',
        account_type: 'DIGITAL_WALLET',
        details: 'Alias: socio.mp',
        current_balance: '-2500.00',
        is_active: true,
        has_movements: true,
        created_at: '2026-12-29T12:05:00Z',
      },
    ]);
    fixture.detectChanges();

    const text = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(text).toContain('Cartera Cheques');
    expect(text).toContain('Cheques / eCheqs en cartera');
    expect(text).toContain('Saldo negativo / A cubrir');
    expect(component.totalBalance()).toBe(7500);

    // 3. Editar nombre, tipo y detalle de MP Socio
    component.openEditAccountModal(component.accounts()[1]);
    component.accountNameDraft = 'Banco Nación CC';
    component.accountTypeDraft = 'BANK_ACCOUNT';
    component.accountDetailsDraft = 'CBU 0110000';
    component.saveAccountModal();

    const updateReq = httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts/a2');
    expect(updateReq.request.method).toBe('PUT');
    expect(updateReq.request.body).toEqual({
      name: 'Banco Nación CC',
      account_type: 'BANK_ACCOUNT',
      details: 'CBU 0110000',
    });
    updateReq.flush({
      id: 'a2',
      name: 'Banco Nación CC',
      account_type: 'BANK_ACCOUNT',
      details: 'CBU 0110000',
      current_balance: '-2500.00',
      is_active: true,
      has_movements: true,
      created_at: '2026-12-29T12:05:00Z',
    });
    httpMock.expectOne('http://localhost:8000/api/v1/cash-movements').flush([]);
    expect(component.accounts()[1].name).toBe('Banco Nación CC');

    // 4. Eliminar físicamente la cuenta a1 que no registra movimientos
    component.requestDeleteAccount(component.accounts()[0]);
    component.executeConfirmedAction();
    const delReq = httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts/a1');
    expect(delReq.request.method).toBe('DELETE');
    delReq.flush(null);
    expect(component.accounts().length).toBe(1);

    // 5. Filtrar vista dedicada de Solo Gastos y eliminar un gasto devolviendo el dinero a la cuenta (#62)
    component.setExpensesOnlyView(true);
    httpMock
      .expectOne('http://localhost:8000/api/v1/cash-movements?expenses_only=true')
      .flush([
        {
          id: 'mov-exp-1',
          cash_account_id: 'a2',
          cash_account_name: 'Banco Nación CC',
          movement_type: 'OPERATING_EXPENSE',
          is_inflow: false,
          amount: '1500.00',
          resulting_balance: '-4000.00',
          description: 'Flete reparto',
          expense_category_id: 'c1',
          expense_category_name: 'Combustible',
          sale_order_id: null,
          purchase_order_id: null,
          created_by_id: 'u1',
          occurred_at: '2026-12-29T13:00:00Z',
        },
      ]);

    expect(component.canDeleteExpenseMovement(component.movements()[0])).toBe(true);
    component.requestDeleteExpense(component.movements()[0]);
    component.executeConfirmedAction();

    const delMovReq = httpMock.expectOne('http://localhost:8000/api/v1/cash-movements/mov-exp-1');
    expect(delMovReq.request.method).toBe('DELETE');
    delMovReq.flush(null);
    httpMock.expectOne('http://localhost:8000/api/v1/cash-accounts').flush([]);
    httpMock
      .expectOne('http://localhost:8000/api/v1/cash-movements?expenses_only=true')
      .flush([]);
  });
});
