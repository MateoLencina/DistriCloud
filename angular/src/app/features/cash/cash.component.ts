import { CurrencyPipe, DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormBuilder, FormsModule, ReactiveFormsModule, Validators } from '@angular/forms';
import { CashApiService } from '../../core/cash/cash-api.service';
import {
  CashAccount,
  CashMovement,
  CashMovementType,
  ExpenseCategory,
} from '../../core/cash/cash.models';
import { compareNumber, compareText, createTableSorter } from '../../shared/table-sort';

export type CashOperationTab = 'expense' | 'income' | 'transfer';

@Component({
  selector: 'app-cash',
  imports: [ReactiveFormsModule, FormsModule, CurrencyPipe, DatePipe],
  templateUrl: './cash.component.html',
  styleUrl: './cash.component.css',
})
export class CashComponent implements OnInit {
  private readonly cashApi = inject(CashApiService);
  private readonly fb = inject(FormBuilder);

  readonly accounts = signal<CashAccount[]>([]);
  readonly expenseCategories = signal<ExpenseCategory[]>([]);
  readonly movements = signal<CashMovement[]>([]);
  readonly activeTab = signal<CashOperationTab>('expense');
  readonly feedback = signal<{ text: string; isError: boolean } | null>(null);
  readonly isSubmitting = signal(false);

  // Renombrado inline de cuenta
  readonly editingAccountId = signal<string | null>(null);
  renameDraft = '';

  // Nueva categoria de gasto
  readonly showNewCategoryForm = signal(false);
  newExpenseCategoryName = '';

  // Filtros del libro diario y vista dedicada de Gastos
  filterAccountId = '';
  filterCategoryId = '';
  readonly expensesOnly = signal(false);

  readonly totalBalance = computed(() =>
    this.accounts().reduce((acc, item) => acc + Number(item.current_balance), 0),
  );

  readonly totalPurchaseExpenses = computed(() =>
    this.movements()
      .filter((m) => m.movement_type === 'SUPPLIER_PAYMENT')
      .reduce((acc, m) => acc + Number(m.amount), 0),
  );

  readonly totalOperatingExpenses = computed(() =>
    this.movements()
      .filter((m) => m.movement_type === 'OPERATING_EXPENSE')
      .reduce((acc, m) => acc + Number(m.amount), 0),
  );

  readonly totalExpensesAmount = computed(
    () => this.totalPurchaseExpenses() + this.totalOperatingExpenses(),
  );

  readonly movementSorter = createTableSorter<
    CashMovement,
    | 'occurred_at'
    | 'cash_account_name'
    | 'movement_type'
    | 'expense_category_name'
    | 'description'
    | 'amount'
    | 'resulting_balance'
  >({
    occurred_at: (a, b, f) => compareText(a.occurred_at, b.occurred_at) * f,
    cash_account_name: (a, b, f) => compareText(a.cash_account_name, b.cash_account_name) * f,
    movement_type: (a, b, f) =>
      compareText(this.movementLabel(a.movement_type), this.movementLabel(b.movement_type)) * f,
    expense_category_name: (a, b, f) =>
      compareText(a.expense_category_name, b.expense_category_name) * f,
    description: (a, b, f) => compareText(a.description, b.description) * f,
    amount: (a, b, f) =>
      compareNumber(
        (a.is_inflow ? 1 : -1) * Number(a.amount),
        (b.is_inflow ? 1 : -1) * Number(b.amount),
      ) * f,
    resulting_balance: (a, b, f) =>
      compareNumber(a.resulting_balance, b.resulting_balance) * f,
  });

  readonly sortedMovements = computed(() => this.movementSorter.sort(this.movements()));

  readonly expenseForm = this.fb.nonNullable.group({
    cash_account_id: ['', [Validators.required]],
    expense_category_id: ['', [Validators.required]],
    amount: [0, [Validators.required, Validators.min(0.01)]],
    description: [''],
  });

  readonly incomeForm = this.fb.nonNullable.group({
    cash_account_id: ['', [Validators.required]],
    amount: [0, [Validators.required, Validators.min(0.01)]],
    description: [''],
  });

  readonly transferForm = this.fb.nonNullable.group({
    from_account_id: ['', [Validators.required]],
    to_account_id: ['', [Validators.required]],
    amount: [0, [Validators.required, Validators.min(0.01)]],
    description: [''],
  });

  ngOnInit(): void {
    this.loadAll();
  }

  loadAll(): void {
    this.cashApi.listAccounts().subscribe({
      next: (accs) => {
        this.accounts.set(accs);
        this.syncDefaultAccountSelections(accs);
      },
      error: () => this.setFeedback('No se pudieron cargar las cuentas de caja.', true),
    });

    this.cashApi.listExpenseCategories().subscribe({
      next: (cats) => {
        this.expenseCategories.set(cats);
        if (cats.length > 0 && !this.expenseForm.controls.expense_category_id.value) {
          const defaultManual =
            cats.find((c) => c.name.toLowerCase() !== 'compra de mercadería') ?? cats[0];
          this.expenseForm.controls.expense_category_id.setValue(defaultManual.id);
        }
      },
    });

    this.loadMovements();
  }

  loadMovements(): void {
    this.cashApi
      .listMovements({
        cashAccountId: this.filterAccountId || undefined,
        expenseCategoryId: this.filterCategoryId || undefined,
        expensesOnly: this.expensesOnly(),
      })
      .subscribe({
        next: (items) => this.movements.set(items),
      });
  }

  setExpensesOnlyView(onlyExpenses: boolean): void {
    this.expensesOnly.set(onlyExpenses);
    this.loadMovements();
  }

  startRename(account: CashAccount): void {
    this.editingAccountId.set(account.id);
    this.renameDraft = account.name;
  }

  cancelRename(): void {
    this.editingAccountId.set(null);
    this.renameDraft = '';
  }

  saveRename(accountId: string): void {
    const clean = this.renameDraft.trim();
    if (clean.length < 2) {
      return;
    }
    this.cashApi.renameAccount(accountId, clean).subscribe({
      next: (updated) => {
        this.accounts.update((list) => list.map((a) => (a.id === updated.id ? updated : a)));
        this.cancelRename();
        this.loadMovements();
        this.setFeedback(`Cuenta renombrada a '${updated.name}'.`, false);
      },
      error: (err: unknown) => this.handleHttpError(err, 'No se pudo renombrar la cuenta.'),
    });
  }

  onCreateExpenseCategory(): void {
    const clean = this.newExpenseCategoryName.trim();
    if (clean.length < 2) {
      return;
    }
    this.cashApi.createExpenseCategory(clean).subscribe({
      next: (created) => {
        this.expenseCategories.update((prev) =>
          [...prev, created].sort((a, b) => a.name.localeCompare(b.name)),
        );
        this.expenseForm.controls.expense_category_id.setValue(created.id);
        this.newExpenseCategoryName = '';
        this.showNewCategoryForm.set(false);
        this.setFeedback(`Categoría de gasto '${created.name}' registrada.`, false);
      },
      error: (err: unknown) =>
        this.handleHttpError(err, 'No se pudo registrar la categoría de gasto.'),
    });
  }

  onSubmitExpense(): void {
    if (this.expenseForm.invalid || this.isSubmitting()) {
      return;
    }
    const raw = this.expenseForm.getRawValue();
    this.isSubmitting.set(true);
    this.cashApi
      .registerExpense({
        cash_account_id: raw.cash_account_id,
        expense_category_id: raw.expense_category_id,
        amount: Number(raw.amount),
        description: raw.description.trim() || null,
      })
      .subscribe({
        next: () => {
          this.isSubmitting.set(false);
          this.expenseForm.patchValue({ amount: 0, description: '' });
          this.loadAll();
          this.setFeedback('Gasto registrado correctamente.', false);
        },
        error: (err: unknown) => {
          this.isSubmitting.set(false);
          this.handleHttpError(err, 'No se pudo registrar el gasto.');
        },
      });
  }

  onSubmitIncome(): void {
    if (this.incomeForm.invalid || this.isSubmitting()) {
      return;
    }
    const raw = this.incomeForm.getRawValue();
    this.isSubmitting.set(true);
    this.cashApi
      .registerIncome({
        cash_account_id: raw.cash_account_id,
        amount: Number(raw.amount),
        description: raw.description.trim() || null,
      })
      .subscribe({
        next: () => {
          this.isSubmitting.set(false);
          this.incomeForm.patchValue({ amount: 0, description: '' });
          this.loadAll();
          this.setFeedback('Ingreso registrado correctamente.', false);
        },
        error: (err: unknown) => {
          this.isSubmitting.set(false);
          this.handleHttpError(err, 'No se pudo registrar el ingreso.');
        },
      });
  }

  onSubmitTransfer(): void {
    if (this.transferForm.invalid || this.isSubmitting()) {
      return;
    }
    const raw = this.transferForm.getRawValue();
    if (raw.from_account_id === raw.to_account_id) {
      this.setFeedback('Elegí una cuenta de origen y una de destino distintas.', true);
      return;
    }
    this.isSubmitting.set(true);
    this.cashApi
      .transferBetweenAccounts({
        from_account_id: raw.from_account_id,
        to_account_id: raw.to_account_id,
        amount: Number(raw.amount),
        description: raw.description.trim() || null,
      })
      .subscribe({
        next: () => {
          this.isSubmitting.set(false);
          this.transferForm.patchValue({ amount: 0, description: '' });
          this.loadAll();
          this.setFeedback('Transferencia entre cuentas registrada.', false);
        },
        error: (err: unknown) => {
          this.isSubmitting.set(false);
          this.handleHttpError(err, 'No se pudo realizar la transferencia.');
        },
      });
  }

  isNegative(value: string | number): boolean {
    return Number(value) < 0;
  }

  movementLabel(type: CashMovementType): string {
    const labels: Record<CashMovementType, string> = {
      MANUAL_INCOME: 'Ingreso / Saldo',
      OPERATING_EXPENSE: 'Gasto Operativo',
      INTERNAL_TRANSFER_IN: 'Transf. Recibida',
      INTERNAL_TRANSFER_OUT: 'Transf. Enviada',
      CUSTOMER_PAYMENT: 'Cobro Venta',
      SUPPLIER_PAYMENT: 'Gasto Compra Mercadería',
      CUSTOMER_REFUND: 'Reembolso Devolución Cliente',
      SUPPLIER_REFUND: 'Reintegro Devolución Proveedor',
    };
    return labels[type];
  }

  private syncDefaultAccountSelections(accs: CashAccount[]): void {
    if (accs.length === 0) {
      return;
    }
    const firstId = accs[0].id;
    const secondId = accs[1]?.id ?? firstId;
    if (!this.expenseForm.controls.cash_account_id.value) {
      this.expenseForm.controls.cash_account_id.setValue(firstId);
    }
    if (!this.incomeForm.controls.cash_account_id.value) {
      this.incomeForm.controls.cash_account_id.setValue(firstId);
    }
    if (!this.transferForm.controls.from_account_id.value) {
      this.transferForm.controls.from_account_id.setValue(firstId);
      this.transferForm.controls.to_account_id.setValue(secondId);
    }
  }

  private handleHttpError(err: unknown, fallback: string): void {
    const detail =
      err instanceof HttpErrorResponse && err.error?.detail ? String(err.error.detail) : fallback;
    this.setFeedback(detail, true);
  }

  private setFeedback(text: string, isError: boolean): void {
    this.feedback.set({ text, isError });
  }
}
