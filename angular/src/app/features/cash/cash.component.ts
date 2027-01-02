import { CurrencyPipe, DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, HostListener, OnInit, computed, inject, signal } from '@angular/core';
import { FormBuilder, FormsModule, ReactiveFormsModule, Validators } from '@angular/forms';
import { CashApiService } from '../../core/cash/cash-api.service';
import {
  CASH_ACCOUNT_TYPE_OPTIONS,
  CashAccount,
  CashAccountType,
  CashMovement,
  CashMovementType,
  ExpenseCategory,
  cashAccountTypeLabel,
  normalizeCashAccountType,
} from '../../core/cash/cash.models';
import {
  ConfirmDialogComponent,
  ConfirmDialogState,
} from '../../shared/confirm-dialog.component';
import { compareNumber, compareText, createTableSorter } from '../../shared/table-sort';

export type CashOperationTab = 'expense' | 'income' | 'transfer';

@Component({
  selector: 'app-cash',
  imports: [ReactiveFormsModule, FormsModule, CurrencyPipe, DatePipe, ConfirmDialogComponent],
  templateUrl: './cash.component.html',
  styleUrl: './cash.component.css',
})
export class CashComponent implements OnInit {
  private readonly cashApi = inject(CashApiService);
  private readonly fb = inject(FormBuilder);

  readonly accountTypeOptions = CASH_ACCOUNT_TYPE_OPTIONS;
  readonly accounts = signal<CashAccount[]>([]);
  readonly expenseCategories = signal<ExpenseCategory[]>([]);
  readonly movements = signal<CashMovement[]>([]);
  readonly activeTab = signal<CashOperationTab>('expense');
  readonly feedback = signal<{ text: string; isError: boolean } | null>(null);
  readonly isSubmitting = signal(false);
  readonly pendingConfirmation = signal<ConfirmDialogState | null>(null);

  // Filtro de visualización de cuentas archivadas
  readonly showArchivedAccounts = signal(false);

  // Modal de creación / edición completa de Cuenta o Diario Financiero (#52)
  readonly accountModalOpen = signal(false);
  readonly editingAccountId = signal<string | null>(null);
  accountNameDraft = '';
  accountTypeDraft: CashAccountType = 'CASH';
  accountDetailsDraft = '';

  // Nueva categoría de gasto
  readonly showNewCategoryForm = signal(false);
  newExpenseCategoryName = '';

  // Filtros del libro diario y vista dedicada de Gastos
  filterAccountId = '';
  filterCategoryId = '';
  readonly expensesOnly = signal(false);

  readonly activeAccounts = computed(() => this.accounts().filter((a) => a.is_active));

  readonly archivedAccountsCount = computed(
    () => this.accounts().filter((a) => !a.is_active).length,
  );

  readonly visibleAccounts = computed(() =>
    this.showArchivedAccounts() ? this.accounts() : this.activeAccounts(),
  );

  readonly totalBalance = computed(() =>
    this.activeAccounts().reduce((acc, item) => acc + Number(item.current_balance), 0),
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

  @HostListener('document:keydown.escape')
  onEscape(): void {
    if (this.pendingConfirmation()) return;
    if (this.accountModalOpen() && !this.isSubmitting()) {
      this.closeAccountModal();
    }
  }

  loadAccounts(): void {
    this.cashApi.listAccounts().subscribe({
      next: (accs) => {
        this.accounts.set(accs);
        this.syncDefaultAccountSelections(accs);
      },
      error: (err: unknown) => this.handleHttpError(err, 'No se pudieron cargar las cuentas.'),
    });
  }

  loadAll(): void {
    this.loadAccounts();

    this.cashApi.listExpenseCategories().subscribe({
      next: (cats) => {
        this.expenseCategories.set(cats);
        if (!this.expenseForm.controls.expense_category_id.value && cats.length > 0) {
          this.expenseForm.controls.expense_category_id.setValue(cats[0].id);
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

  openCreateAccountModal(): void {
    this.editingAccountId.set(null);
    this.accountNameDraft = '';
    this.accountTypeDraft = 'CASH';
    this.accountDetailsDraft = '';
    this.accountModalOpen.set(true);
  }

  openEditAccountModal(account: CashAccount): void {
    this.editingAccountId.set(account.id);
    this.accountNameDraft = account.name;
    this.accountTypeDraft = normalizeCashAccountType(account.account_type);
    this.accountDetailsDraft = account.details ?? '';
    this.accountModalOpen.set(true);
  }

  closeAccountModal(): void {
    this.accountModalOpen.set(false);
    this.editingAccountId.set(null);
  }

  saveAccountModal(): void {
    const cleanName = this.accountNameDraft.trim();
    if (cleanName.length < 2 || this.isSubmitting()) {
      return;
    }

    const payload = {
      name: cleanName,
      account_type: this.accountTypeDraft,
      details: this.accountDetailsDraft.trim() || null,
    };

    this.isSubmitting.set(true);
    const targetId = this.editingAccountId();
    const req$ = targetId
      ? this.cashApi.updateAccount(targetId, payload)
      : this.cashApi.createAccount(payload);

    req$.subscribe({
      next: (saved) => {
        this.isSubmitting.set(false);
        if (targetId) {
          this.accounts.update((prev) => prev.map((a) => (a.id === saved.id ? saved : a)));
          this.loadMovements();
          this.setFeedback(`Cuenta '${saved.name}' actualizada.`, false);
        } else {
          this.accounts.update((prev) => {
            const next = [...prev, saved];
            this.syncDefaultAccountSelections(next);
            return next;
          });
          this.setFeedback(`Cuenta '${saved.name}' creada correctamente.`, false);
        }
        this.closeAccountModal();
      },
      error: (err: unknown) => {
        this.isSubmitting.set(false);
        this.handleHttpError(err, 'No se pudo guardar la cuenta.');
      },
    });
  }

  onToggleAccountArchive(account: CashAccount): void {
    const nextActive = !account.is_active;
    this.cashApi.setAccountStatus(account.id, nextActive).subscribe({
      next: (updated) => {
        this.accounts.update((prev) => {
          const next = prev.map((a) => (a.id === updated.id ? updated : a));
          this.syncDefaultAccountSelections(next);
          return next;
        });
        this.setFeedback(
          `Cuenta '${updated.name}' ${updated.is_active ? 'reactivada' : 'archivada'}.`,
          false,
        );
      },
      error: (err: unknown) =>
        this.handleHttpError(err, 'No se pudo cambiar el estado de la cuenta.'),
    });
  }

  requestDeleteAccount(account: CashAccount): void {
    this.pendingConfirmation.set({
      title: 'Eliminar cuenta financiera',
      message: `¿Estás seguro de que querés eliminar la cuenta "${account.name}"? Esta acción es permanente (solo disponible porque aún no registra movimientos).`,
      confirmLabel: 'Sí, eliminar cuenta',
      cancelLabel: 'Cancelar',
      onConfirm: () => {
        this.isSubmitting.set(true);
        this.cashApi.deleteAccount(account.id).subscribe({
          next: () => {
            this.isSubmitting.set(false);
            this.pendingConfirmation.set(null);
            this.accounts.update((prev) => {
              const next = prev.filter((a) => a.id !== account.id);
              this.syncDefaultAccountSelections(next);
              return next;
            });
            this.setFeedback(`Cuenta '${account.name}' eliminada.`, false);
          },
          error: (err: unknown) => {
            this.isSubmitting.set(false);
            this.pendingConfirmation.set(null);
            this.handleHttpError(err, 'No se pudo eliminar la cuenta.');
          },
        });
      },
    });
  }

  executeConfirmedAction(): void {
    const dlg = this.pendingConfirmation();
    if (dlg) {
      dlg.onConfirm();
    }
  }

  dismissConfirmation(): void {
    if (!this.isSubmitting()) {
      this.pendingConfirmation.set(null);
    }
  }

  canDeleteExpenseMovement(mov: CashMovement): boolean {
    return (
      mov.movement_type === 'OPERATING_EXPENSE' || mov.movement_type === 'SUPPLIER_PAYMENT'
    );
  }

  requestDeleteExpense(mov: CashMovement): void {
    if (!this.canDeleteExpenseMovement(mov)) {
      return;
    }
    this.pendingConfirmation.set({
      title: 'Eliminar gasto y devolver dinero',
      message: `¿Confirmás eliminar este gasto de $${mov.amount} (${mov.description || this.movementLabel(mov.movement_type)})? El importe volverá automáticamente al saldo de "${mov.cash_account_name}".`,
      confirmLabel: 'Sí, eliminar y reintegrar',
      cancelLabel: 'Cancelar',
      onConfirm: () => {
        this.isSubmitting.set(true);
        this.cashApi.deleteMovement(mov.id).subscribe({
          next: () => {
            this.isSubmitting.set(false);
            this.pendingConfirmation.set(null);
            this.loadAccounts();
            this.loadMovements();
            this.setFeedback(
              `Gasto eliminado: se reintegraron $${mov.amount} a '${mov.cash_account_name}'.`,
              false,
            );
          },
          error: (err: unknown) => {
            this.isSubmitting.set(false);
            this.pendingConfirmation.set(null);
            this.handleHttpError(err, 'No se pudo eliminar el gasto.');
          },
        });
      },
    });
  }

  onCreateExpenseCategory(): void {
    const cleaned = this.newExpenseCategoryName.trim();
    if (cleaned.length < 2) {
      return;
    }

    this.cashApi.createExpenseCategory(cleaned).subscribe({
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
        this.handleHttpError(err, 'No se pudo crear la categoría de gasto.'),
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
          this.setFeedback('Gasto registrado y descontado de la cuenta.', false);
        },
        error: (err: unknown) => {
          this.isSubmitting.set(false);
          this.handleHttpError(err, 'No se pudo registrar el gasto.');
        },
      });
  }

  onSubmitTransfer(): void {
    if (this.transferForm.invalid || this.isSubmitting()) {
      return;
    }
    const raw = this.transferForm.getRawValue();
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
          this.setFeedback('Transferencia entre cuentas realizada.', false);
        },
        error: (err: unknown) => {
          this.isSubmitting.set(false);
          this.handleHttpError(err, 'No se pudo realizar la transferencia.');
        },
      });
  }

  accountTypeName(type: CashAccountType): string {
    return cashAccountTypeLabel(type);
  }

  accountTypeHint(type: CashAccountType): string {
    const norm = normalizeCashAccountType(type);
    return this.accountTypeOptions.find((o) => o.value === norm)?.hint ?? '';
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

  private syncDefaultAccountSelections(allAccs: CashAccount[]): void {
    const active = allAccs.filter((a) => a.is_active);
    const activeIds = new Set(active.map((a) => a.id));
    if (active.length === 0) {
      this.expenseForm.controls.cash_account_id.setValue('');
      this.incomeForm.controls.cash_account_id.setValue('');
      this.transferForm.controls.from_account_id.setValue('');
      this.transferForm.controls.to_account_id.setValue('');
      return;
    }

    const firstId = active[0].id;
    const secondId = active[1]?.id ?? firstId;

    if (!activeIds.has(this.expenseForm.controls.cash_account_id.value)) {
      this.expenseForm.controls.cash_account_id.setValue(firstId);
    }
    if (!activeIds.has(this.incomeForm.controls.cash_account_id.value)) {
      this.incomeForm.controls.cash_account_id.setValue(firstId);
    }
    if (!activeIds.has(this.transferForm.controls.from_account_id.value)) {
      this.transferForm.controls.from_account_id.setValue(firstId);
    }
    if (!activeIds.has(this.transferForm.controls.to_account_id.value)) {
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
