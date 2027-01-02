import { CurrencyPipe, DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, HostListener, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { AccountsApiService } from '../../core/accounts/accounts-api.service';
import {
  AccountDirectoryItem,
  AccountsDirectoryOverview,
  AccountStatement,
  CreditNote,
  CreditSettlementMode,
  OpenOrderBalance,
  OrderKind,
  PartyKind,
  StatementEntryKind,
  buildWhatsAppStatementSummary,
} from '../../core/accounts/accounts.models';
import { CashApiService } from '../../core/cash/cash-api.service';
import { CashAccount } from '../../core/cash/cash.models';
import { CatalogApiService } from '../../core/catalog/catalog-api.service';
import { Product } from '../../core/catalog/catalog.models';
import { taxConditionLabel } from '../../core/fiscal/fiscal.models';
import { SettingsApiService } from '../../core/settings/settings-api.service';
import {
  PartyAutocompleteComponent,
  PartyOption,
} from '../../shared/party-autocomplete.component';
import { ProductAutocompleteComponent } from '../../shared/product-autocomplete.component';
import { compareNumber, compareText, createTableSorter } from '../../shared/table-sort';

export interface DraftCreditNoteLine {
  product_id: string;
  quantity: number;
  unit_amount: number;
}

export interface FifoSimulatedSlice {
  order_number: string;
  current_remaining: number;
  will_apply: number;
  remaining_after: number;
}

const EMPTY_OVERVIEW: AccountsDirectoryOverview = {
  total_receivable: '0.00',
  total_payable: '0.00',
  customers_with_debt_count: 0,
  suppliers_with_debt_count: 0,
  credit_notes_count: 0,
  items: [],
};

@Component({
  selector: 'app-contacts',
  imports: [
    FormsModule,
    CurrencyPipe,
    DatePipe,
    PartyAutocompleteComponent,
    ProductAutocompleteComponent,
  ],
  templateUrl: './contacts.component.html',
  styleUrl: './contacts.component.css',
})
export class ContactsComponent implements OnInit {
  private readonly accountsApi = inject(AccountsApiService);
  private readonly cashApi = inject(CashApiService);
  private readonly catalogApi = inject(CatalogApiService);
  private readonly settingsApi = inject(SettingsApiService);

  readonly overview = signal<AccountsDirectoryOverview>(EMPTY_OVERVIEW);
  readonly allContacts = signal<AccountDirectoryItem[]>([]);
  readonly creditNotes = signal<CreditNote[]>([]);
  readonly products = signal<Product[]>([]);
  readonly cashAccounts = signal<CashAccount[]>([]);

  readonly activeCashAccounts = computed(() =>
    this.cashAccounts().filter((a) => a.is_active),
  );

  readonly feedback = signal<{ text: string; isError: boolean } | null>(null);
  readonly isSubmitting = signal(false);

  // Filtros del Directorio 360°
  readonly filterPartyType = signal<'ALL' | PartyKind>('ALL');
  readonly onlyWithBalance = signal(false);
  filterSearch = '';

  // Panel de historial de Notas de Crédito e Importación de Contactos (#62)
  readonly showCreditNotesPanel = signal(false);
  readonly showContactsImportPanel = signal(false);
  readonly isImportingContacts = signal(false);
  selectedContactsFile: File | null = null;
  defaultImportPartyType: PartyKind = 'CUSTOMER';
  updateExistingContactsOnImport = true;

  // Extracto Cronológico Imprimible del Contacto Seleccionado
  readonly activeStatement = signal<AccountStatement | null>(null);
  readonly loadingStatement = signal(false);
  statementStartDate = '';
  statementEndDate = '';

  // Modal de Cobro / Pago Global "A Cuenta" con Simulador FIFO
  readonly fifoModalOpen = signal(false);
  readonly fifoTargetParty = signal<{ id: string; type: PartyKind; name: string; pendingDebt: number } | null>(null);
  readonly fifoOpenOrders = signal<OpenOrderBalance[]>([]);
  fifoCashAccountId = '';
  readonly fifoAmount = signal<number>(0);
  fifoDescription = '';

  // Modal de Emisión de Nota de Crédito / Devolución
  readonly creditNoteModalOpen = signal(false);
  readonly cnOrderType = signal<OrderKind>('SALE');
  readonly cnPartyId = signal<string>('');
  readonly cnRelatedOrderId = signal<string>('');
  readonly cnPartyOrders = signal<OpenOrderBalance[]>([]);
  cnSettlementMode: CreditSettlementMode = 'ACCOUNT_CREDIT';
  cnCashAccountId = '';
  cnRestockItems = true;
  cnReason = '';
  readonly cnLines = signal<DraftCreditNoteLine[]>([]);

  readonly totalReceivableNum = computed(() => Number(this.overview().total_receivable));
  readonly totalPayableNum = computed(() => Number(this.overview().total_payable));

  readonly directorySorter = createTableSorter<
    AccountDirectoryItem,
    | 'name'
    | 'party_type'
    | 'city'
    | 'tax_id'
    | 'orders_count'
    | 'total_billed'
    | 'total_paid'
    | 'net_balance'
  >(
    {
      name: (a, b, f) => compareText(a.name, b.name) * f,
      party_type: (a, b, f) => compareText(a.party_type, b.party_type) * f,
      city: (a, b, f) => compareText(a.city, b.city) * f,
      tax_id: (a, b, f) => compareText(a.tax_id, b.tax_id) * f,
      orders_count: (a, b, f) => compareNumber(a.orders_count, b.orders_count) * f,
      total_billed: (a, b, f) => compareNumber(a.total_billed, b.total_billed) * f,
      total_paid: (a, b, f) =>
        compareNumber(
          Number(a.total_paid) + Number(a.total_credited),
          Number(b.total_paid) + Number(b.total_credited),
        ) * f,
      net_balance: (a, b, f) => compareNumber(a.net_balance, b.net_balance) * f,
    },
    (a, b) => compareNumber(Math.abs(Number(b.net_balance)), Math.abs(Number(a.net_balance))),
  );

  readonly sortedDirectoryItems = computed(() =>
    this.directorySorter.sort(this.overview().items),
  );

  readonly cnPartyOptions = computed<PartyOption[]>(() => {
    const targetKind: PartyKind = this.cnOrderType() === 'SALE' ? 'CUSTOMER' : 'SUPPLIER';
    return this.allContacts()
      .filter((item) => item.party_type === targetKind)
      .map((item) => ({
        id: item.party_id,
        name: item.name,
        tax_id: item.tax_id,
        detail: item.city || item.phone || null,
      }));
  });

  readonly cnDraftTotal = computed(() =>
    this.cnLines().reduce(
      (acc, ln) => acc + Math.max(0, Number(ln.quantity) || 0) * Math.max(0, Number(ln.unit_amount) || 0),
      0,
    ),
  );

  readonly fifoSimulation = computed<{
    slices: FifoSimulatedSlice[];
    appliedTotal: number;
    advanceExcess: number;
  }>(() => {
    let remaining = Math.max(0, Number(this.fifoAmount()) || 0);
    const ordered = [...this.fifoOpenOrders()]
      .filter((o) => Number(o.remaining_amount) > 0)
      .sort((a, b) => a.created_at.localeCompare(b.created_at));

    const slices: FifoSimulatedSlice[] = [];
    let appliedTotal = 0;
    for (const ord of ordered) {
      if (remaining <= 0) break;
      const debt = Number(ord.remaining_amount);
      const willApply = Math.min(remaining, debt);
      const remAfter = Math.round((debt - willApply) * 100) / 100;
      slices.push({
        order_number: ord.order_number,
        current_remaining: debt,
        will_apply: willApply,
        remaining_after: remAfter,
      });
      remaining = Math.round((remaining - willApply) * 100) / 100;
      appliedTotal = Math.round((appliedTotal + willApply) * 100) / 100;
    }

    return {
      slices,
      appliedTotal,
      advanceExcess: remaining,
    };
  });

  ngOnInit(): void {
    this.loadDirectory();
    this.loadAllContactsCache();
    this.cashApi.listAccounts().subscribe({
      next: (accs) => this.cashAccounts.set(accs),
    });
    this.catalogApi.listProducts().subscribe({
      next: (prods) => this.products.set(prods),
    });
  }

  @HostListener('document:keydown.escape')
  onEscape(): void {
    if (this.isSubmitting()) return;
    if (this.fifoModalOpen()) {
      this.fifoModalOpen.set(false);
    } else if (this.creditNoteModalOpen()) {
      this.creditNoteModalOpen.set(false);
    }
  }

  loadDirectory(): void {
    this.accountsApi
      .listContactsDirectory({
        partyType: this.filterPartyType(),
        onlyWithBalance: this.onlyWithBalance(),
        search: this.filterSearch,
      })
      .subscribe({
        next: (res) => this.overview.set(res),
        error: (err) => this.handleHttpError(err, 'No se pudo cargar el directorio de contactos.'),
      });
  }

  private loadAllContactsCache(): void {
    this.accountsApi.listContactsDirectory({ partyType: 'ALL' }).subscribe({
      next: (res) => this.allContacts.set(res.items),
    });
  }

  setPartyTypeFilter(kind: 'ALL' | PartyKind): void {
    this.filterPartyType.set(kind);
    this.loadDirectory();
  }

  toggleOnlyWithBalance(): void {
    this.onlyWithBalance.update((v) => !v);
    this.loadDirectory();
  }

  toggleCreditNotesHistory(): void {
    const next = !this.showCreditNotesPanel();
    this.showCreditNotesPanel.set(next);
    if (next) {
      this.loadCreditNotes();
    }
  }

  loadCreditNotes(): void {
    this.accountsApi.listCreditNotes().subscribe({
      next: (notes) => this.creditNotes.set(notes),
    });
  }

  openStatement(item: { party_id: string; party_type: PartyKind }): void {
    this.loadingStatement.set(true);
    const req$ =
      item.party_type === 'CUSTOMER'
        ? this.accountsApi.getCustomerStatement(
            item.party_id,
            this.statementStartDate || undefined,
            this.statementEndDate || undefined,
          )
        : this.accountsApi.getSupplierStatement(
            item.party_id,
            this.statementStartDate || undefined,
            this.statementEndDate || undefined,
          );

    req$.subscribe({
      next: (stmt) => {
        this.activeStatement.set(stmt);
        this.loadingStatement.set(false);
      },
      error: (err) => {
        this.loadingStatement.set(false);
        this.handleHttpError(err, 'No se pudo cargar el extracto de cuenta corriente.');
      },
    });
  }

  refreshActiveStatement(): void {
    const current = this.activeStatement();
    if (!current) return;
    this.openStatement({ party_id: current.party_id, party_type: current.party_type });
  }

  clearStatementDates(): void {
    this.statementStartDate = '';
    this.statementEndDate = '';
    this.refreshActiveStatement();
  }

  printStatement(): void {
    window.print();
  }

  copyStatementWhatsApp(): void {
    const stmt = this.activeStatement();
    if (!stmt) return;
    const text = buildWhatsAppStatementSummary(stmt);
    if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
      void navigator.clipboard.writeText(text);
    }
    this.feedback.set({
      text: `Resumen de cuenta corriente de '${stmt.party_name}' copiado al portapapeles para WhatsApp.`,
      isError: false,
    });
  }

  openFifoModalForItem(item: AccountDirectoryItem): void {
    const debt = Number(item.pending_debt);
    this.fifoTargetParty.set({
      id: item.party_id,
      type: item.party_type,
      name: item.name,
      pendingDebt: debt,
    });
    this.fifoCashAccountId = this.resolveDefaultCashAccountId(item.party_type);
    this.fifoAmount.set(debt > 0 ? debt : 0);
    this.fifoDescription = '';
    this.fifoOpenOrders.set([]);
    this.fifoModalOpen.set(true);

    const stmt$ =
      item.party_type === 'CUSTOMER'
        ? this.accountsApi.getCustomerStatement(item.party_id)
        : this.accountsApi.getSupplierStatement(item.party_id);
    stmt$.subscribe({
      next: (stmt) => this.fifoOpenOrders.set(stmt.recent_orders),
    });
  }

  openFifoModalFromStatement(stmt: AccountStatement): void {
    const openDebt = stmt.recent_orders.reduce(
      (acc, o) => acc + Number(o.remaining_amount),
      0,
    );
    this.fifoTargetParty.set({
      id: stmt.party_id,
      type: stmt.party_type,
      name: stmt.party_name,
      pendingDebt: Math.round(openDebt * 100) / 100,
    });
    this.fifoCashAccountId = this.resolveDefaultCashAccountId(stmt.party_type);
    this.fifoAmount.set(openDebt > 0 ? Math.round(openDebt * 100) / 100 : 0);
    this.fifoDescription = '';
    this.fifoOpenOrders.set(stmt.recent_orders);
    this.fifoModalOpen.set(true);
  }

  submitFifoPayment(): void {
    const target = this.fifoTargetParty();
    const amount = Number(this.fifoAmount());
    if (!target || !this.fifoCashAccountId || amount <= 0 || this.isSubmitting()) {
      return;
    }

    this.isSubmitting.set(true);
    const payload = {
      cash_account_id: this.fifoCashAccountId,
      amount,
      description: this.fifoDescription.trim() || null,
    };
    const req$ =
      target.type === 'CUSTOMER'
        ? this.accountsApi.registerCustomerFifoPayment(target.id, payload)
        : this.accountsApi.registerSupplierFifoPayment(target.id, payload);

    req$.subscribe({
      next: (res) => {
        this.isSubmitting.set(false);
        this.fifoModalOpen.set(false);
        this.loadDirectory();
        this.loadAllContactsCache();
        if (this.activeStatement()?.party_id === target.id) {
          this.refreshActiveStatement();
        }
        const verb = target.type === 'CUSTOMER' ? 'Cobro FIFO registrado' : 'Pago FIFO registrado';
        this.feedback.set({
          text: `${verb} para '${res.party_name}': aplicado a ${res.allocations.length} comprobante(s).`,
          isError: false,
        });
      },
      error: (err) => {
        this.isSubmitting.set(false);
        this.handleHttpError(err, 'No se pudo registrar la operación a cuenta.');
      },
    });
  }

  openNewCreditNoteModal(preset?: { partyId?: string; partyType?: PartyKind }): void {
    const kind: OrderKind = preset?.partyType === 'SUPPLIER' ? 'PURCHASE' : 'SALE';
    this.cnOrderType.set(kind);
    this.cnPartyId.set(preset?.partyId ?? '');
    this.cnRelatedOrderId.set('');
    this.cnPartyOrders.set([]);
    this.cnSettlementMode = 'ACCOUNT_CREDIT';
    this.cnCashAccountId = this.resolveDefaultCashAccountId(
      kind === 'SALE' ? 'CUSTOMER' : 'SUPPLIER',
    );
    this.cnRestockItems = true;
    this.cnReason = '';
    this.cnLines.set([{ product_id: '', quantity: 1, unit_amount: 0 }]);
    this.creditNoteModalOpen.set(true);

    if (preset?.partyId) {
      this.loadPartyOrdersForCreditNote(preset.partyId, kind);
    }
  }

  onCreditNoteTypeChange(newKind: OrderKind): void {
    this.cnOrderType.set(newKind);
    this.cnPartyId.set('');
    this.cnRelatedOrderId.set('');
    this.cnPartyOrders.set([]);
    this.cnCashAccountId = this.resolveDefaultCashAccountId(
      newKind === 'SALE' ? 'CUSTOMER' : 'SUPPLIER',
    );
    this.cnLines.set([{ product_id: '', quantity: 1, unit_amount: 0 }]);
  }

  onCreditNotePartySelected(opt: PartyOption): void {
    this.cnPartyId.set(opt.id);
    this.cnRelatedOrderId.set('');
    this.loadPartyOrdersForCreditNote(opt.id, this.cnOrderType());
  }

  private loadPartyOrdersForCreditNote(partyId: string, kind: OrderKind): void {
    const req$ =
      kind === 'SALE'
        ? this.accountsApi.getCustomerStatement(partyId)
        : this.accountsApi.getSupplierStatement(partyId);
    req$.subscribe({
      next: (stmt) => this.cnPartyOrders.set(stmt.recent_orders),
    });
  }

  onRelatedOrderChange(orderId: string): void {
    this.cnRelatedOrderId.set(orderId);
    const found = this.cnPartyOrders().find((o) => o.order_id === orderId);
    if (found && found.lines.length > 0) {
      this.cnLines.set(
        found.lines.map((ln) => ({
          product_id: ln.product_id,
          quantity: ln.quantity,
          unit_amount: Number(ln.unit_amount),
        })),
      );
    }
  }

  onCnProductSelected(index: number, prod: Product): void {
    const price =
      this.cnOrderType() === 'SALE' ? Number(prod.sale_price) : Number(prod.cost_price_1);
    this.cnLines.update((rows) =>
      rows.map((r, i) =>
        i === index ? { ...r, product_id: prod.id, unit_amount: price } : r,
      ),
    );
  }

  updateCnLine(index: number, field: 'quantity' | 'unit_amount', raw: number): void {
    const val = Number(raw) || 0;
    this.cnLines.update((rows) =>
      rows.map((r, i) => (i === index ? { ...r, [field]: val } : r)),
    );
  }

  addCnLine(): void {
    this.cnLines.update((rows) => [...rows, { product_id: '', quantity: 1, unit_amount: 0 }]);
  }

  removeCnLine(index: number): void {
    this.cnLines.update((rows) => rows.filter((_, i) => i !== index));
  }

  submitCreditNote(): void {
    const partyId = this.cnPartyId();
    const validLines = this.cnLines().filter(
      (ln) => ln.product_id && Number(ln.quantity) > 0 && Number(ln.unit_amount) > 0,
    );
    if (!partyId || validLines.length === 0 || this.isSubmitting()) {
      this.feedback.set({
        text: 'Seleccioná el contacto y al menos un producto devuelto con cantidad e importe mayor a cero.',
        isError: true,
      });
      return;
    }

    const isSale = this.cnOrderType() === 'SALE';
    this.isSubmitting.set(true);
    this.accountsApi
      .createCreditNote({
        order_type: this.cnOrderType(),
        customer_id: isSale ? partyId : null,
        supplier_id: !isSale ? partyId : null,
        sale_order_id: isSale && this.cnRelatedOrderId() ? this.cnRelatedOrderId() : null,
        purchase_order_id: !isSale && this.cnRelatedOrderId() ? this.cnRelatedOrderId() : null,
        settlement_mode: this.cnSettlementMode,
        cash_account_id:
          this.cnSettlementMode === 'CASH_REFUND' ? this.cnCashAccountId || null : null,
        restock_items: this.cnRestockItems,
        reason: this.cnReason.trim() || null,
        lines: validLines.map((ln) => ({
          product_id: ln.product_id,
          quantity: Number(ln.quantity),
          unit_amount: Number(ln.unit_amount),
        })),
      })
      .subscribe({
        next: (created) => {
          this.isSubmitting.set(false);
          this.creditNoteModalOpen.set(false);
          this.loadDirectory();
          this.loadAllContactsCache();
          if (this.showCreditNotesPanel()) {
            this.loadCreditNotes();
          }
          if (this.activeStatement()?.party_id === partyId) {
            this.refreshActiveStatement();
          }
          this.feedback.set({
            text: `Nota de Crédito ${created.credit_note_number} emitida correctamente por $${created.total_amount}.`,
            isError: false,
          });
        },
        error: (err) => {
          this.isSubmitting.set(false);
          this.handleHttpError(err, 'No se pudo emitir la Nota de Crédito / Devolución.');
        },
      });
  }

  entryTypeLabel(kind: StatementEntryKind): string {
    const map: Record<StatementEntryKind, string> = {
      ORDER: 'Pedido',
      PAYMENT: 'Cobro / Pago',
      CREDIT_NOTE: 'Nota de Crédito',
      ADVANCE: 'Anticipo',
      REFUND: 'Reembolso Caja',
    };
    return map[kind];
  }

  formatTaxCond(cond: AccountDirectoryItem['tax_condition']): string {
    return cond ? taxConditionLabel(cond) : '—';
  }

  num(val: string | number): number {
    return Number(val) || 0;
  }

  exportContacts(format: 'xlsx' | 'csv'): void {
    const scope = this.filterPartyType();
    this.accountsApi.exportContacts(format, scope).subscribe({
      next: (blob) => {
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        const prefix =
          scope === 'CUSTOMER' ? 'clientes' : scope === 'SUPPLIER' ? 'proveedores' : 'contactos';
        link.download = `${prefix}_districloud.${format}`;
        link.click();
        URL.revokeObjectURL(url);
      },
      error: (err) => this.handleHttpError(err, 'No se pudo exportar la lista de contactos.'),
    });
  }

  onContactsFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    this.selectedContactsFile = input.files && input.files.length > 0 ? input.files[0] : null;
  }

  async submitContactsImport(): Promise<void> {
    if (!this.selectedContactsFile || this.isImportingContacts()) {
      return;
    }
    this.isImportingContacts.set(true);
    try {
      const buffer = await this.selectedContactsFile.arrayBuffer();
      const bytes = new Uint8Array(buffer);
      let binary = '';
      for (let i = 0; i < bytes.length; i += 0x8000) {
        binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
      }
      const base64 = btoa(binary);
      this.accountsApi
        .importContacts({
          filename: this.selectedContactsFile.name,
          content_base64: base64,
          default_party_type: this.defaultImportPartyType,
          update_existing: this.updateExistingContactsOnImport,
        })
        .subscribe({
          next: (res) => {
            this.isImportingContacts.set(false);
            this.selectedContactsFile = null;
            this.showContactsImportPanel.set(false);
            this.loadDirectory();
            this.loadAllContactsCache();
            this.feedback.set({
              text: `Importación completada: Clientes (+${res.customers_created} nuevos, ${res.customers_updated} actualizados) · Proveedores (+${res.suppliers_created} nuevos, ${res.suppliers_updated} actualizados).`,
              isError: false,
            });
          },
          error: (err) => {
            this.isImportingContacts.set(false);
            this.handleHttpError(err, 'No se pudo importar el archivo de contactos.');
          },
        });
    } catch {
      this.isImportingContacts.set(false);
      this.feedback.set({ text: 'No se pudo leer el archivo seleccionado.', isError: true });
    }
  }

  private resolveDefaultCashAccountId(_partyType: PartyKind): string {
    const preferred = this.settingsApi.cachedSettings()?.default_cash_account_id;
    const list = this.activeCashAccounts();
    if (preferred && list.some((a) => a.id === preferred)) {
      return preferred;
    }
    return list[0]?.id ?? '';
  }

  private handleHttpError(err: unknown, fallback: string): void {
    const detail =
      err instanceof HttpErrorResponse && err.error?.detail ? String(err.error.detail) : fallback;
    this.feedback.set({ text: detail, isError: true });
  }
}
