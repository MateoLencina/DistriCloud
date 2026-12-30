import { CurrencyPipe, DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute } from '@angular/router';
import { UserProfile, UserRole } from '../../core/auth/auth.models';
import { AuthService } from '../../core/auth/auth.service';
import { CashApiService } from '../../core/cash/cash-api.service';
import {
  CASH_ACCOUNT_TYPE_OPTIONS,
  CashAccount,
  CashAccountType,
  ExpenseCategory,
  cashAccountTypeLabel,
  normalizeCashAccountType,
} from '../../core/cash/cash.models';
import { OrderDeliveryStatus } from '../../core/purchases/purchases.models';
import { SettingsApiService } from '../../core/settings/settings-api.service';
import {
  AuditEvent,
  FontScale,
  HeaderAlignment,
  InvoiceColumnsConfig,
  InvoiceDesignSettings,
  InvoiceTemplatePreset,
  LogoSize,
  PaperFormat,
  PriceRoundingStep,
  TableBorderStyle,
  buildInvoicePreset,
  createDefaultInvoiceDesign,
} from '../../core/settings/settings.models';
import { ThemeMode, ThemeService } from '../../core/theme/theme.service';
import {
  ConfirmDialogComponent,
  ConfirmDialogState,
} from '../../shared/confirm-dialog.component';
import {
  InvoiceCompanySummary,
  InvoiceViewerData,
  OrderInvoiceViewerComponent,
} from '../../shared/order-invoice-viewer.component';
import { compareText, createTableSorter } from '../../shared/table-sort';
import { FiscalComponent } from '../fiscal/fiscal.component';

export type SettingsTab =
  | 'apariencia'
  | 'comprobantes'
  | 'negocio'
  | 'cajas'
  | 'fiscal'
  | 'usuarios'
  | 'respaldos';

const VALID_TABS: ReadonlySet<string> = new Set<SettingsTab>([
  'apariencia',
  'comprobantes',
  'negocio',
  'cajas',
  'fiscal',
  'usuarios',
  'respaldos',
]);

function hasAtLeastOneColumn(cols: InvoiceColumnsConfig): boolean {
  return (
    cols.show_code ||
    cols.show_quantity ||
    cols.show_description ||
    cols.show_unit_price ||
    cols.show_discount ||
    cols.show_vat ||
    cols.show_subtotal
  );
}

@Component({
  selector: 'app-settings',
  imports: [
    FormsModule,
    CurrencyPipe,
    DatePipe,
    ConfirmDialogComponent,
    OrderInvoiceViewerComponent,
    FiscalComponent,
  ],
  templateUrl: './settings.component.html',
  styles: `
    .settings-page {
      display: flex;
      flex-direction: column;
      gap: 1.2rem;
    }

    .settings-header h1 {
      margin: 0 0 0.25rem;
      font-size: 1.4rem;
    }

    .settings-subtitle {
      margin: 0;
      color: var(--dc-muted);
      font-size: 0.9rem;
    }

    .settings-panel {
      background: var(--dc-surface);
      border: 1px solid var(--dc-border);
      border-radius: 10px;
      padding: 1.25rem;
      display: flex;
      flex-direction: column;
      gap: 1.05rem;
    }

    .settings-panel h2 {
      margin: 0;
      font-size: 1.12rem;
    }

    .settings-panel h3 {
      margin: 0.25rem 0 0;
      font-size: 0.96rem;
    }

    .section-desc {
      margin: 0.2rem 0 0;
      font-size: 0.84rem;
      color: var(--dc-muted);
    }

    .form-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
      gap: 0.85rem;
    }

    .field {
      display: flex;
      flex-direction: column;
      gap: 0.3rem;
    }

    .field label {
      font-size: 0.82rem;
      font-weight: 600;
    }

    .switch-row {
      display: flex;
      align-items: flex-start;
      gap: 0.6rem;
      padding: 0.65rem 0.85rem;
      border: 1px solid var(--dc-border);
      border-radius: 8px;
      cursor: pointer;
    }

    .switch-row input[type='checkbox'] {
      margin-top: 0.18rem;
      width: 17px;
      height: 17px;
      accent-color: var(--dc-accent);
    }

    .inline-bar,
    .actions-end {
      display: flex;
      align-items: center;
      gap: 0.55rem;
      flex-wrap: wrap;
    }

    .actions-end {
      justify-content: flex-end;
    }

    .divider {
      border: none;
      border-top: 1px solid var(--dc-border);
      margin: 0.2rem 0;
    }

    .feedback-banner {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 0.7rem 1rem;
      border-radius: 8px;
      background: #ecfdf5;
      color: #065f46;
      border: 1px solid #a7f3d0;
      font-size: 0.88rem;
    }

    .feedback-banner.error {
      background: #fef2f2;
      color: #b91c1c;
      border-color: #fecaca;
    }

    .btn-primary,
    .btn-secondary {
      padding: 0.5rem 0.92rem;
      border-radius: 7px;
      font-weight: 600;
      font-size: 0.85rem;
      cursor: pointer;
      border: 1px solid transparent;
    }

    .btn-primary {
      background: var(--dc-topbar-bg);
      color: #fff;
    }

    .btn-primary:disabled {
      opacity: 0.55;
      cursor: not-allowed;
    }

    .btn-secondary {
      background: var(--dc-surface);
      border-color: var(--dc-border);
      color: var(--dc-text);
    }

    .btn-mini {
      padding: 0.26rem 0.55rem;
      font-size: 0.76rem;
      border-radius: 6px;
      border: 1px solid var(--dc-border);
      background: var(--dc-surface);
      color: var(--dc-text);
      cursor: pointer;
    }

    .btn-mini.danger {
      color: #b91c1c;
      border-color: #fecaca;
    }

    .erp-table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.87rem;
    }

    .erp-table th,
    .erp-table td {
      padding: 0.58rem 0.5rem;
      border-bottom: 1px solid var(--dc-border);
      text-align: left;
    }

    .erp-table .num {
      text-align: right;
    }

    .badge {
      display: inline-block;
      font-size: 0.74rem;
      font-weight: 600;
      padding: 0.18rem 0.5rem;
      border-radius: 999px;
      background: #ecfdf5;
      color: #065f46;
    }

    .badge.inactive {
      background: #f1f5f9;
      color: #64748b;
    }
  `,
})
export class SettingsComponent implements OnInit {
  readonly auth = inject(AuthService);
  readonly theme = inject(ThemeService);
  private readonly settingsApi = inject(SettingsApiService);
  private readonly cashApi = inject(CashApiService);
  private readonly route = inject(ActivatedRoute);

  readonly activeTab = signal<SettingsTab>('apariencia');
  readonly feedback = signal<{ text: string; isError: boolean } | null>(null);
  readonly isSaving = signal(false);
  readonly pendingConfirmation = signal<ConfirmDialogState | null>(null);

  // Negocio y Reglas Comerciales
  companyName = 'DistriCloud';
  companyPhone = '';
  companyAddress = '';
  companyEmail = '';
  defaultMarginPercent = 30;
  priceRoundingStep: PriceRoundingStep = 1;
  allowNegativeStockDelivery = true;
  defaultMinStockAlert = 0;
  defaultOrderInitialStatus: OrderDeliveryStatus = 'DRAFT';
  saleOrderPrefix = 'S';
  purchaseOrderPrefix = 'P';
  hideCancelledOrdersByDefault = true;
  showOrderMarginPreview = true;
  defaultCashAccountId = '';

  // Diseñador Visual de Comprobantes e Impresión (#40)
  readonly invoiceDesign = signal<InvoiceDesignSettings>(createDefaultInvoiceDesign());
  readonly previewDocMode = signal<'sale' | 'purchase'>('sale');
  readonly brandColorPalette = [
    '#5c3d59',
    '#017e84',
    '#1e3a8a',
    '#047857',
    '#0f172a',
    '#b45309',
  ];

  readonly previewCompany = computed<InvoiceCompanySummary>(() => ({
    name: this.companyName.trim() || 'DistriCloud',
    phone: this.companyPhone.trim() || '3442-555000',
    address: this.companyAddress.trim() || 'Entre Ríos, Argentina',
    email: this.companyEmail.trim() || null,
  }));

  readonly samplePreviewInvoices = computed<InvoiceViewerData[]>(() => {
    const mode = this.previewDocMode();
    if (mode === 'purchase') {
      return [
        {
          id: 'preview-purchase-1',
          order_number: `${this.purchaseOrderPrefix || 'P'}00042`,
          invoice_type: 'X',
          counterparty_name: 'Distribuidora Mayorista Arcor S.A.',
          counterparty_tax_id: '30-50279317-5',
          counterparty_tax_condition: 'RESPONSABLE_INSCRIPTO',
          counterparty_address: 'Parque Industrial Norte',
          counterparty_phone: '011-4321-9000',
          created_at: '2026-12-28T10:30:00Z',
          delivery_status: 'DELIVERED',
          payment_status: 'PARTIAL',
          subtotal_amount: '48500.00',
          global_discount_percent: '5.00',
          global_discount_amount: '0.00',
          discount_amount: '2425.00',
          total_amount: '46075.00',
          paid_amount: '30000.00',
          remaining_amount: '16075.00',
          notes: 'Reposición semanal de mercadería',
          lines: [
            {
              id: 'pl-1',
              product_code: '200',
              product_name: 'Aceite Girasol 900ml (Caja x12)',
              quantity: 2,
              unit_amount: '18500.00',
              discount_percent: '0.00',
              vat_rate: '21.00',
              line_total: '37000.00',
            },
            {
              id: 'pl-2',
              product_code: '305',
              product_name: 'Detergente Concentrado 500ml',
              quantity: 10,
              unit_amount: '1150.00',
              discount_percent: '0.00',
              vat_rate: '21.00',
              line_total: '11500.00',
            },
          ],
        },
      ];
    }

    return [
      {
        id: 'preview-sale-1',
        order_number: `${this.saleOrderPrefix || 'S'}00128`,
        invoice_type: 'X',
        counterparty_name: 'Kiosco y Despensa El Sol',
        counterparty_tax_id: '20-34567890-1',
        counterparty_tax_condition: 'MONOTRIBUTO',
        counterparty_address: 'San Martín 450, Centro',
        counterparty_phone: '3442-555111',
        account_balance: '18400.00',
        created_at: '2026-12-28T16:15:00Z',
        delivery_status: 'DELIVERED',
        payment_status: 'PARTIAL',
        subtotal_amount: '21500.00',
        global_discount_percent: '0.00',
        global_discount_amount: '500.00',
        discount_amount: '500.00',
        total_amount: '21000.00',
        paid_amount: '15000.00',
        remaining_amount: '6000.00',
        notes: 'Entregar por la tarde',
        lines: [
          {
            id: 'sl-1',
            product_code: '100',
            product_name: 'Actron 400 (Blíster x10)',
            quantity: 3,
            unit_amount: '3500.00',
            discount_percent: '0.00',
            vat_rate: '21.00',
            line_total: '10500.00',
          },
          {
            id: 'sl-2',
            product_code: '204',
            product_name: 'Alfajor Triple Chocolate',
            quantity: 10,
            unit_amount: '950.00',
            discount_percent: '10.00',
            vat_rate: '21.00',
            line_total: '8550.00',
          },
          {
            id: 'sl-3',
            product_code: '1005',
            product_name: 'Encendedor Transparente',
            quantity: 5,
            unit_amount: '490.00',
            discount_percent: '0.00',
            vat_rate: '21.00',
            line_total: '2450.00',
          },
        ],
      },
    ];
  });

  readonly canSaveInvoiceDesign = computed(() => {
    const d = this.invoiceDesign();
    return (
      !this.isSaving() &&
      hasAtLeastOneColumn(d.sale_columns) &&
      hasAtLeastOneColumn(d.purchase_columns)
    );
  });

  // Cajas y Finanzas (#52: ABM dinámico y 8 modalidades)
  readonly accountTypeOptions = CASH_ACCOUNT_TYPE_OPTIONS;
  readonly cashAccounts = signal<CashAccount[]>([]);
  readonly expenseCategories = signal<ExpenseCategory[]>([]);
  newAccountName = '';
  newAccountType: CashAccountType = 'CASH';
  newAccountDetails = '';
  readonly editingAccountId = signal<string | null>(null);
  renameAccountDraft = '';
  editAccountTypeDraft: CashAccountType = 'CASH';
  editAccountDetailsDraft = '';
  newExpenseCatName = '';

  // Mi Perfil y Equipo (Usuarios)
  profileFullName = '';
  currentPassword = '';
  newPassword = '';
  readonly users = signal<UserProfile[]>([]);
  newMemberName = '';
  newMemberEmail = '';
  newMemberPassword = '';
  newMemberRole: UserRole = 'PARTNER';

  // Respaldos y Auditoría
  readonly auditEvents = signal<AuditEvent[]>([]);
  readonly isDownloadingBackup = signal(false);

  readonly userSorter = createTableSorter<UserProfile, 'full_name' | 'email' | 'role' | 'status'>({
    full_name: (a, b, f) => compareText(a.full_name, b.full_name) * f,
    email: (a, b, f) => compareText(a.email, b.email) * f,
    role: (a, b, f) => compareText(a.role, b.role) * f,
    status: (a, b, f) =>
      compareText(a.is_active ? 'Activo' : 'Inactivo', b.is_active ? 'Activo' : 'Inactivo') * f,
  });
  readonly sortedUsers = computed(() => this.userSorter.sort(this.users()));

  readonly auditSorter = createTableSorter<
    AuditEvent,
    'occurred_at' | 'category' | 'title' | 'detail' | 'actor_name'
  >({
    occurred_at: (a, b, f) => compareText(a.occurred_at, b.occurred_at) * f,
    category: (a, b, f) => compareText(a.category, b.category) * f,
    title: (a, b, f) => compareText(a.title, b.title) * f,
    detail: (a, b, f) => compareText(a.detail, b.detail) * f,
    actor_name: (a, b, f) => compareText(a.actor_name, b.actor_name) * f,
  });
  readonly sortedAuditEvents = computed(() => this.auditSorter.sort(this.auditEvents()));

  ngOnInit(): void {
    const routeTab =
      this.route.snapshot.queryParamMap.get('tab') ||
      (this.route.snapshot.data['tab'] as string | undefined);
    if (routeTab && VALID_TABS.has(routeTab)) {
      this.activeTab.set(routeTab as SettingsTab);
    }

    this.profileFullName = this.auth.currentUser()?.full_name ?? '';
    this.loadSettings();
    this.loadCashData();
    if (this.auth.isAdmin()) {
      this.loadUsers();
    }
    if (this.activeTab() === 'respaldos') {
      this.loadAuditEvents();
    }
  }

  selectTab(tab: SettingsTab): void {
    this.activeTab.set(tab);
    this.feedback.set(null);
    if (tab === 'respaldos' && this.auditEvents().length === 0) {
      this.loadAuditEvents();
    }
    if (tab === 'usuarios' && this.auth.isAdmin() && this.users().length === 0) {
      this.loadUsers();
    }
  }

  setThemeMode(mode: ThemeMode): void {
    this.theme.setMode(mode);
  }

  loadSettings(): void {
    this.settingsApi.getSettings().subscribe({
      next: (cfg) => {
        this.companyName = cfg.company_name;
        this.companyPhone = cfg.company_phone ?? '';
        this.companyAddress = cfg.company_address ?? '';
        this.companyEmail = cfg.company_email ?? '';
        this.defaultMarginPercent = Number(cfg.default_margin_percent);
        this.priceRoundingStep = cfg.price_rounding_step;
        this.allowNegativeStockDelivery = cfg.allow_negative_stock_delivery;
        this.defaultMinStockAlert = cfg.default_min_stock_alert;
        this.defaultOrderInitialStatus = cfg.default_order_initial_status;
        this.saleOrderPrefix = cfg.sale_order_prefix;
        this.purchaseOrderPrefix = cfg.purchase_order_prefix;
        this.hideCancelledOrdersByDefault = cfg.hide_cancelled_orders_by_default;
        this.showOrderMarginPreview = cfg.show_order_margin_preview ?? true;
        this.defaultCashAccountId = cfg.default_cash_account_id ?? '';
        this.invoiceDesign.set(
          cfg.invoice_design
            ? {
                ...cfg.invoice_design,
                sale_columns: { ...cfg.invoice_design.sale_columns },
                purchase_columns: { ...cfg.invoice_design.purchase_columns },
              }
            : createDefaultInvoiceDesign(),
        );
      },
      error: (err: unknown) =>
        this.handleHttpError(err, 'No se pudo cargar la configuración del sistema.'),
    });
  }

  applyInvoicePreset(preset: InvoiceTemplatePreset): void {
    this.invoiceDesign.update((curr) => buildInvoicePreset(preset, curr));
  }

  patchDesign<K extends keyof InvoiceDesignSettings>(
    key: K,
    value: InvoiceDesignSettings[K],
  ): void {
    this.invoiceDesign.update((curr) => ({ ...curr, [key]: value }));
  }

  patchSaleColumn(col: keyof InvoiceColumnsConfig, checked: boolean): void {
    this.invoiceDesign.update((curr) => ({
      ...curr,
      sale_columns: { ...curr.sale_columns, [col]: Boolean(checked) },
    }));
  }

  patchPurchaseColumn(col: keyof InvoiceColumnsConfig, checked: boolean): void {
    this.invoiceDesign.update((curr) => ({
      ...curr,
      purchase_columns: { ...curr.purchase_columns, [col]: Boolean(checked) },
    }));
  }

  onLogoFileSelected(event: Event): void {
    const inputEl = event.target as HTMLInputElement;
    const file = inputEl.files && inputEl.files.length > 0 ? inputEl.files[0] : null;
    if (!file) {
      return;
    }
    if (!file.type.startsWith('image/')) {
      this.setFeedback('Seleccioná una imagen válida (PNG, JPG, WebP o SVG).', true);
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      const result = typeof reader.result === 'string' ? reader.result : null;
      if (!result) {
        return;
      }
      if (file.type === 'image/svg+xml' || result.length <= 120_000) {
        this.patchDesign('logo_data_url', result);
        return;
      }
      this.downscaleLogoDataUrl(result);
    };
    reader.readAsDataURL(file);
    inputEl.value = '';
  }

  removeLogo(): void {
    this.patchDesign('logo_data_url', null);
  }

  onSaveInvoiceDesign(): void {
    if (!this.canSaveInvoiceDesign()) {
      this.setFeedback(
        'Dejá al menos una columna visible tanto en Ventas como en Compras.',
        true,
      );
      return;
    }
    this.isSaving.set(true);
    this.settingsApi.updateInvoiceDesign(this.invoiceDesign()).subscribe({
      next: (saved) => {
        this.isSaving.set(false);
        if (saved.invoice_design) {
          this.invoiceDesign.set({
            ...saved.invoice_design,
            sale_columns: { ...saved.invoice_design.sale_columns },
            purchase_columns: { ...saved.invoice_design.purchase_columns },
          });
        }
        this.setFeedback(
          'Diseño de facturas y comprobantes guardado. Ya se aplica al imprimir Ventas y Compras.',
          false,
        );
      },
      error: (err: unknown) => {
        this.isSaving.set(false);
        this.handleHttpError(err, 'No se pudo guardar el diseño de comprobantes.');
      },
    });
  }

  printSamplePreview(): void {
    window.print();
  }

  setLogoSize(size: LogoSize): void {
    this.patchDesign('logo_size', size);
  }

  setHeaderAlignment(align: HeaderAlignment): void {
    this.patchDesign('header_alignment', align);
  }

  setFontScale(scale: FontScale): void {
    this.patchDesign('font_scale', scale);
  }

  setTableBorders(style: TableBorderStyle): void {
    this.patchDesign('table_border_style', style);
  }

  setPaperFormat(fmt: PaperFormat): void {
    this.patchDesign('paper_format', fmt);
  }

  onSaveSettings(): void {
    if (this.isSaving() || this.companyName.trim().length < 2) {
      return;
    }
    this.isSaving.set(true);
    this.settingsApi
      .updateSettings({
        company_name: this.companyName.trim(),
        company_phone: this.companyPhone.trim() || null,
        company_address: this.companyAddress.trim() || null,
        company_email: this.companyEmail.trim() || null,
        default_margin_percent: Math.max(0, Number(this.defaultMarginPercent) || 0),
        price_rounding_step: Number(this.priceRoundingStep) as PriceRoundingStep,
        allow_negative_stock_delivery: this.allowNegativeStockDelivery,
        default_min_stock_alert: Math.max(0, Math.trunc(Number(this.defaultMinStockAlert) || 0)),
        default_order_initial_status: this.defaultOrderInitialStatus,
        sale_order_prefix: this.saleOrderPrefix.trim() || 'S',
        purchase_order_prefix: this.purchaseOrderPrefix.trim() || 'P',
        hide_cancelled_orders_by_default: this.hideCancelledOrdersByDefault,
        show_order_margin_preview: this.showOrderMarginPreview,
        default_cash_account_id: this.defaultCashAccountId || null,
      })
      .subscribe({
        next: () => {
          this.isSaving.set(false);
          this.setFeedback('Ajustes y reglas comerciales guardados correctamente.', false);
        },
        error: (err: unknown) => {
          this.isSaving.set(false);
          this.handleHttpError(err, 'No se pudieron guardar los ajustes.');
        },
      });
  }

  loadCashData(): void {
    this.cashApi.listAccounts().subscribe({
      next: (accs) => this.cashAccounts.set(accs),
    });
    this.cashApi.listExpenseCategories().subscribe({
      next: (cats) => this.expenseCategories.set(cats),
    });
  }

  onCreateCashAccount(): void {
    const clean = this.newAccountName.trim();
    if (clean.length < 2) {
      return;
    }
    this.cashApi
      .createAccount({
        name: clean,
        account_type: this.newAccountType,
        details: this.newAccountDetails.trim() || null,
      })
      .subscribe({
        next: (created) => {
          this.cashAccounts.update((prev) => [...prev, created]);
          this.newAccountName = '';
          this.newAccountDetails = '';
          this.setFeedback(`Cuenta '${created.name}' creada.`, false);
        },
        error: (err: unknown) => this.handleHttpError(err, 'No se pudo crear la cuenta.'),
      });
  }

  startRenameAccount(acc: CashAccount): void {
    this.editingAccountId.set(acc.id);
    this.renameAccountDraft = acc.name;
    this.editAccountTypeDraft = normalizeCashAccountType(acc.account_type);
    this.editAccountDetailsDraft = acc.details ?? '';
  }

  saveRenameAccount(accId: string): void {
    const clean = this.renameAccountDraft.trim();
    if (clean.length < 2) {
      return;
    }
    this.cashApi
      .updateAccount(accId, {
        name: clean,
        account_type: this.editAccountTypeDraft,
        details: this.editAccountDetailsDraft.trim() || null,
      })
      .subscribe({
        next: (updated) => {
          this.cashAccounts.update((prev) => prev.map((a) => (a.id === updated.id ? updated : a)));
          this.editingAccountId.set(null);
          this.setFeedback(`Cuenta '${updated.name}' actualizada.`, false);
        },
        error: (err: unknown) => this.handleHttpError(err, 'No se pudo actualizar la cuenta.'),
      });
  }

  onToggleAccountStatus(acc: CashAccount): void {
    this.cashApi.setAccountStatus(acc.id, !acc.is_active).subscribe({
      next: (updated) => {
        this.cashAccounts.update((prev) => prev.map((a) => (a.id === updated.id ? updated : a)));
        this.setFeedback(
          `Cuenta '${updated.name}' ${updated.is_active ? 'reactivada' : 'archivada'}.`,
          false,
        );
      },
      error: (err: unknown) =>
        this.handleHttpError(err, 'No se pudo cambiar el estado de la cuenta.'),
    });
  }

  requestDeleteCashAccount(acc: CashAccount): void {
    this.pendingConfirmation.set({
      title: 'Eliminar cuenta financiera',
      message: `¿Estás seguro de que querés eliminar la cuenta "${acc.name}"?`,
      confirmLabel: 'Sí, eliminar',
      cancelLabel: 'Cancelar',
      onConfirm: () => {
        this.cashApi.deleteAccount(acc.id).subscribe({
          next: () => {
            this.cashAccounts.update((prev) => prev.filter((a) => a.id !== acc.id));
            if (this.defaultCashAccountId === acc.id) {
              this.defaultCashAccountId = '';
            }
            this.setFeedback(`Cuenta '${acc.name}' eliminada.`, false);
          },
          error: (err: unknown) =>
            this.handleHttpError(err, 'No se pudo eliminar la cuenta.'),
        });
      },
    });
  }

  accountTypeLabel(type: CashAccountType): string {
    return cashAccountTypeLabel(type);
  }

  onCreateExpenseCategory(): void {
    const clean = this.newExpenseCatName.trim();
    if (clean.length < 2) {
      return;
    }
    this.cashApi.createExpenseCategory(clean).subscribe({
      next: (created) => {
        this.expenseCategories.update((prev) =>
          [...prev, created].sort((a, b) => a.name.localeCompare(b.name)),
        );
        this.newExpenseCatName = '';
        this.setFeedback(`Categoría de gasto '${created.name}' creada.`, false);
      },
      error: (err: unknown) => this.handleHttpError(err, 'No se pudo crear la categoría.'),
    });
  }

  requestDeleteExpenseCategory(cat: ExpenseCategory): void {
    this.pendingConfirmation.set({
      title: 'Eliminar categoría de gasto',
      message: `¿Estás seguro de que querés eliminar la categoría "${cat.name}"?`,
      confirmLabel: 'Sí, eliminar',
      cancelLabel: 'No',
      onConfirm: () => {
        this.cashApi.deleteExpenseCategory(cat.id).subscribe({
          next: () => {
            this.expenseCategories.update((prev) => prev.filter((c) => c.id !== cat.id));
            this.setFeedback(`Categoría '${cat.name}' eliminada.`, false);
          },
          error: (err: unknown) =>
            this.handleHttpError(err, 'No se pudo eliminar la categoría de gasto.'),
        });
      },
    });
  }

  onSaveOwnProfile(): void {
    const clean = this.profileFullName.trim();
    if (clean.length < 2) {
      return;
    }
    this.auth.updateOwnProfile(clean).subscribe({
      next: (updated) => {
        this.users.update((prev) => prev.map((u) => (u.id === updated.id ? updated : u)));
        this.setFeedback('Tu nombre de perfil se actualizó correctamente.', false);
      },
      error: (err: unknown) => this.handleHttpError(err, 'No se pudo actualizar tu perfil.'),
    });
  }

  onChangeOwnPassword(): void {
    if (!this.currentPassword || this.newPassword.length < 8) {
      return;
    }
    this.auth.changeOwnPassword(this.currentPassword, this.newPassword).subscribe({
      next: () => {
        this.currentPassword = '';
        this.newPassword = '';
        this.setFeedback('Tu contraseña se actualizó correctamente.', false);
      },
      error: (err: unknown) => this.handleHttpError(err, 'No se pudo cambiar la contraseña.'),
    });
  }

  loadUsers(): void {
    this.auth.listUsers().subscribe({
      next: (list) => this.users.set(list),
    });
  }

  onCreateMember(): void {
    const name = this.newMemberName.trim();
    const email = this.newMemberEmail.trim();
    if (name.length < 2 || !email || this.newMemberPassword.length < 8) {
      return;
    }
    this.auth
      .createUser({
        full_name: name,
        email,
        password: this.newMemberPassword,
        role: this.newMemberRole,
      })
      .subscribe({
        next: (created) => {
          this.users.update((prev) => [...prev, created]);
          this.newMemberName = '';
          this.newMemberEmail = '';
          this.newMemberPassword = '';
          this.newMemberRole = 'PARTNER';
          this.setFeedback(`Integrante '${created.full_name}' registrado.`, false);
        },
        error: (err: unknown) => this.handleHttpError(err, 'No se pudo registrar el integrante.'),
      });
  }

  onToggleUserRole(user: UserProfile): void {
    const nextRole: UserRole = user.role === 'ADMIN' ? 'PARTNER' : 'ADMIN';
    this.auth.adminUpdateUser(user.id, { role: nextRole }).subscribe({
      next: (updated) => {
        this.users.update((prev) => prev.map((u) => (u.id === updated.id ? updated : u)));
        this.setFeedback(`Rol de '${updated.full_name}' cambiado a ${updated.role}.`, false);
      },
      error: (err: unknown) => this.handleHttpError(err, 'No se pudo modificar el rol.'),
    });
  }

  onToggleUserActive(user: UserProfile): void {
    this.auth.adminUpdateUser(user.id, { is_active: !user.is_active }).subscribe({
      next: (updated) => {
        this.users.update((prev) => prev.map((u) => (u.id === updated.id ? updated : u)));
        this.setFeedback(
          `Usuario '${updated.full_name}' ${updated.is_active ? 'activado' : 'desactivado'}.`,
          false,
        );
      },
      error: (err: unknown) =>
        this.handleHttpError(err, 'No se pudo cambiar el estado del usuario.'),
    });
  }

  loadAuditEvents(): void {
    this.settingsApi.listAuditEvents().subscribe({
      next: (items) => this.auditEvents.set(items),
      error: (err: unknown) =>
        this.handleHttpError(err, 'No se pudieron cargar los eventos de auditoría.'),
    });
  }

  onDownloadBackup(): void {
    if (this.isDownloadingBackup()) {
      return;
    }
    this.isDownloadingBackup.set(true);
    this.settingsApi.downloadBackupZip().subscribe({
      next: (blob) => {
        this.isDownloadingBackup.set(false);
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        const day = new Date().toISOString().slice(0, 10).replace(/-/g, '');
        link.href = url;
        link.download = `respaldo_districloud_${day}.zip`;
        link.click();
        URL.revokeObjectURL(url);
        this.setFeedback('Backup integral (.zip con 5 planillas Excel) descargado.', false);
      },
      error: (err: unknown) => {
        this.isDownloadingBackup.set(false);
        this.handleHttpError(err, 'No se pudo generar el respaldo del sistema.');
      },
    });
  }

  executeConfirmedAction(): void {
    const state = this.pendingConfirmation();
    this.pendingConfirmation.set(null);
    state?.onConfirm();
  }

  dismissConfirmation(): void {
    this.pendingConfirmation.set(null);
  }

  auditCategoryLabel(cat: AuditEvent['category']): string {
    const map: Record<AuditEvent['category'], string> = {
      SALE: 'Ventas',
      PURCHASE: 'Compras',
      CASH: 'Cajas',
      STOCK: 'Stock',
    };
    return map[cat];
  }

  private downscaleLogoDataUrl(sourceUrl: string): void {
    const img = new Image();
    img.onload = () => {
      const maxW = 320;
      const maxH = 140;
      const ratio = Math.min(1, maxW / img.width, maxH / img.height);
      const w = Math.max(1, Math.round(img.width * ratio));
      const h = Math.max(1, Math.round(img.height * ratio));
      const canvas = document.createElement('canvas');
      canvas.width = w;
      canvas.height = h;
      const ctx = canvas.getContext('2d');
      if (!ctx) {
        this.patchDesign('logo_data_url', sourceUrl);
        return;
      }
      ctx.drawImage(img, 0, 0, w, h);
      this.patchDesign('logo_data_url', canvas.toDataURL('image/png'));
    };
    img.onerror = () => {
      this.setFeedback('No se pudo procesar la imagen del logo.', true);
    };
    img.src = sourceUrl;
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
