import { CurrencyPipe, DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import {
  Component,
  ElementRef,
  HostListener,
  OnInit,
  computed,
  inject,
  signal,
  viewChild,
  viewChildren,
} from '@angular/core';
import { FormsModule } from '@angular/forms';
import { CashApiService } from '../../core/cash/cash-api.service';
import { CashAccount } from '../../core/cash/cash.models';
import { CatalogApiService } from '../../core/catalog/catalog-api.service';
import {
  Product,
  calculateSuggestedSalePrice,
} from '../../core/catalog/catalog.models';
import { FiscalApiService } from '../../core/fiscal/fiscal-api.service';
import {
  ArgentineInvoiceType,
  FiscalProfile,
  TaxCondition,
  taxConditionLabel,
} from '../../core/fiscal/fiscal.models';
import { PurchasesApiService } from '../../core/purchases/purchases-api.service';
import {
  CatalogCostTarget,
  OrderDeliveryStatus,
  OrderGroupBy,
  PaymentStatus,
  PurchaseOrder,
  PurchaseOrderFilters,
  Supplier,
  roundCommercialSalePrice,
} from '../../core/purchases/purchases.models';
import { computeNetLineTotal } from '../../core/sales/sales.models';
import { SettingsApiService } from '../../core/settings/settings-api.service';
import {
  ConfirmDialogComponent,
  ConfirmDialogState,
} from '../../shared/confirm-dialog.component';
import {
  InvoiceViewerData,
  OrderInvoiceViewerComponent,
} from '../../shared/order-invoice-viewer.component';
import {
  INITIAL_ORDER_LINES_RUNWAY_PX,
  computeExpandedRunwayPx,
  computeFloatingMenuStyle,
  scrollOrderLineIntoComfortView,
} from '../../shared/order-ui-helpers';
import {
  PartyAutocompleteComponent,
  PartyOption,
} from '../../shared/party-autocomplete.component';
import { ProductAutocompleteComponent } from '../../shared/product-autocomplete.component';
import { StockAvailabilityBadgeComponent } from '../../shared/stock-availability-badge.component';
import { compareNumber, compareText, createTableSorter } from '../../shared/table-sort';

export interface DraftPurchaseLine {
  product_id: string;
  quantity: number;
  unit_cost: number;
  discount_percent: number;
}

export type OrderStatusFilterOption = 'ALL' | 'DRAFT' | 'CONFIRMED' | 'DELIVERED';

export interface PurchaseOrderGroup {
  key: string;
  label: string;
  orders: PurchaseOrder[];
  totalAmount: number;
  remainingAmount: number;
}

function toIsoDate(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function arrayBufferToBase64(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  let binary = '';
  const chunkSize = 0x8000;
  for (let i = 0; i < bytes.length; i += chunkSize) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunkSize));
  }
  return btoa(binary);
}

@Component({
  selector: 'app-purchases',
  imports: [
    FormsModule,
    CurrencyPipe,
    DatePipe,
    ConfirmDialogComponent,
    StockAvailabilityBadgeComponent,
    OrderInvoiceViewerComponent,
    PartyAutocompleteComponent,
    ProductAutocompleteComponent,
  ],
  templateUrl: './purchases.component.html',
  styleUrl: './purchases.component.css',
})
export class PurchasesComponent implements OnInit {
  private readonly purchasesApi = inject(PurchasesApiService);
  private readonly catalogApi = inject(CatalogApiService);
  private readonly cashApi = inject(CashApiService);
  private readonly fiscalApi = inject(FiscalApiService);
  private readonly settingsApi = inject(SettingsApiService);

  readonly suppliers = signal<Supplier[]>([]);
  readonly products = signal<Product[]>([]);
  readonly cashAccounts = signal<CashAccount[]>([]);
  readonly activeCashAccounts = computed(() =>
    this.cashAccounts().filter((a) => a.is_active),
  );
  readonly defaultInitialOrderStatus = computed<OrderDeliveryStatus>(
    () => this.settingsApi.cachedSettings()?.default_order_initial_status ?? 'DRAFT',
  );
  readonly showMarginPreview = computed(() => this.settingsApi.showOrderMarginPreview());
  readonly orders = signal<PurchaseOrder[]>([]);

  readonly feedback = signal<{ text: string; isError: boolean } | null>(null);
  readonly isSubmitting = signal(false);
  readonly pendingConfirmation = signal<ConfirmDialogState | null>(null);

  readonly showSupplierForm = signal(false);
  readonly showSupplierImport = signal(false);
  readonly isImportingSuppliers = signal(false);
  selectedSupplierImportFile: File | null = null;
  updateExistingSuppliersOnImport = true;
  readonly editingSupplierId = signal<string | null>(null);
  newSupplierName = '';
  newSupplierCity = '';
  newSupplierTaxId = '';
  newSupplierTaxCondition: '' | TaxCondition = '';
  readonly fiscalProfile = signal<FiscalProfile | null>(null);

  // Filtros estilo Odoo y Agrupación
  filterSearch = '';
  filterSupplierId = '';
  filterStatusOption: OrderStatusFilterOption = 'ALL';
  filterPaymentStatus: '' | PaymentStatus = '';
  filterStartDate = '';
  filterEndDate = '';
  datePreset: 'ALL' | 'TODAY' | 'MONTH' | 'CUSTOM' = 'ALL';
  readonly groupBy = signal<OrderGroupBy>('NONE');

  // Selección masiva con checkbox a la izquierda
  readonly selectedIds = signal<string[]>([]);
  readonly openActionMenuId = signal<string | null>(null);
  readonly actionMenuStyle = signal<Record<string, string>>({});
  batchCashAccountId = '';

  readonly lineProductInputs = viewChildren(ProductAutocompleteComponent);
  readonly linesScrollContainer = viewChild<ElementRef<HTMLElement>>('linesScrollContainer');
  readonly linesRunwayPx = signal<number>(INITIAL_ORDER_LINES_RUNWAY_PX);
  private lastLinesScrollTop = 0;
  readonly showOrderForm = signal(false);
  readonly editingOrderId = signal<string | null>(null);
  readonly editingOrderNumber = signal<string>('');
  readonly editingOrderStatus = signal<OrderDeliveryStatus>('DRAFT');
  selectedSupplierId = '';
  purchaseInvoiceType: ArgentineInvoiceType = 'X';
  orderNotes = '';
  readonly globalDiscountPercent = signal<number>(0);
  readonly globalDiscountAmount = signal<number>(0);
  private readonly _costUpdateTarget = signal<CatalogCostTarget>('COST_1');
  private readonly _recalculateSalePrices = signal<boolean>(false);

  get costUpdateTarget(): CatalogCostTarget {
    return this._costUpdateTarget();
  }
  set costUpdateTarget(value: CatalogCostTarget) {
    this._costUpdateTarget.set(value);
    if (value === 'NONE') {
      this._recalculateSalePrices.set(false);
    }
  }

  get updateProductCosts(): boolean {
    return this._costUpdateTarget() !== 'NONE';
  }
  set updateProductCosts(value: boolean) {
    this._costUpdateTarget.set(value ? 'COST_1' : 'NONE');
  }

  get recalculateSalePrices(): boolean {
    return this._recalculateSalePrices();
  }
  set recalculateSalePrices(value: boolean) {
    this._recalculateSalePrices.set(Boolean(value));
  }

  readonly draftLines = signal<DraftPurchaseLine[]>([]);

  readonly payingOrder = signal<PurchaseOrder | null>(null);
  paymentAccountId = '';
  paymentAmount = 0;
  paymentNotes = '';

  readonly selectedInvoices = signal<InvoiceViewerData[]>([]);

  readonly totalSupplierDebt = computed(() =>
    this.orders()
      .filter((o) => o.delivery_status !== 'CANCELLED')
      .reduce((acc, o) => acc + Number(o.remaining_amount), 0),
  );

  readonly supplierOptions = computed<PartyOption[]>(() =>
    this.suppliers().map((s) => ({
      id: s.id,
      name: s.name,
      tax_id: s.tax_id,
      detail: s.city || null,
    })),
  );

  readonly supplierSorter = createTableSorter<
    Supplier,
    'name' | 'tax_id' | 'tax_condition' | 'city'
  >(
    {
      name: (a, b, f) => compareText(a.name, b.name) * f,
      tax_id: (a, b, f) => compareText(a.tax_id, b.tax_id) * f,
      tax_condition: (a, b, f) =>
        compareText(this.formatTaxCond(a.tax_condition), this.formatTaxCond(b.tax_condition)) * f,
      city: (a, b, f) => compareText(a.city, b.city) * f,
    },
    (a, b) => compareText(a.name, b.name),
  );

  readonly sortedSuppliers = computed(() => this.supplierSorter.sort(this.suppliers()));

  readonly orderSorter = createTableSorter<
    PurchaseOrder,
    | 'order_number'
    | 'created_at'
    | 'supplier_name'
    | 'delivery_status'
    | 'payment_status'
    | 'total_amount'
    | 'paid_amount'
    | 'remaining_amount'
  >(
    {
      order_number: (a, b, f) => compareText(a.order_number, b.order_number) * f,
      created_at: (a, b, f) => compareText(a.created_at, b.created_at) * f,
      supplier_name: (a, b, f) => compareText(a.supplier_name, b.supplier_name) * f,
      delivery_status: (a, b, f) =>
        compareText(this.deliveryLabel(a.delivery_status), this.deliveryLabel(b.delivery_status)) *
        f,
      payment_status: (a, b, f) =>
        compareText(this.paymentLabel(a.payment_status), this.paymentLabel(b.payment_status)) * f,
      total_amount: (a, b, f) => compareNumber(a.total_amount, b.total_amount) * f,
      paid_amount: (a, b, f) => compareNumber(a.paid_amount, b.paid_amount) * f,
      remaining_amount: (a, b, f) => compareNumber(a.remaining_amount, b.remaining_amount) * f,
    },
    (a, b) => compareText(b.order_number, a.order_number),
  );

  readonly selectedOrders = computed(() => {
    const ids = new Set(this.selectedIds());
    return this.orders().filter((o) => ids.has(o.id));
  });

  readonly allVisibleSelected = computed(
    () =>
      this.orders().length > 0 &&
      this.orders().every((o) => this.selectedIds().includes(o.id)),
  );

  readonly canBatchConfirm = computed(() => {
    const sel = this.selectedOrders();
    return (
      sel.length > 0 &&
      sel.some((o) => o.delivery_status === 'DRAFT') &&
      sel.every((o) => o.delivery_status !== 'CANCELLED' && o.delivery_status !== 'DELIVERED')
    );
  });

  readonly canBatchDeliver = computed(() => {
    const sel = this.selectedOrders();
    return (
      sel.length > 0 &&
      sel.some((o) => o.delivery_status === 'DRAFT' || o.delivery_status === 'CONFIRMED') &&
      sel.every((o) => o.delivery_status !== 'CANCELLED')
    );
  });

  readonly selectedPendingTotal = computed(() =>
    this.selectedOrders()
      .filter((o) => o.delivery_status !== 'CANCELLED')
      .reduce((acc, o) => acc + Number(o.remaining_amount), 0),
  );

  readonly canBatchPay = computed(
    () =>
      this.selectedOrders().length > 0 &&
      this.selectedPendingTotal() > 0 &&
      this.selectedOrders().every((o) => o.delivery_status !== 'CANCELLED'),
  );

  readonly visibleOrdersTotal = computed(() =>
    this.orders().reduce((acc, o) => acc + Number(o.total_amount), 0),
  );

  readonly visibleOrdersPaid = computed(() =>
    this.orders().reduce((acc, o) => acc + Number(o.paid_amount), 0),
  );

  readonly visibleOrdersRemaining = computed(() =>
    this.orders().reduce((acc, o) => acc + Number(o.remaining_amount), 0),
  );

  readonly orderGroups = computed<PurchaseOrderGroup[]>(() => {
    const list = this.orderSorter.sort(this.orders());
    const mode = this.groupBy();
    if (mode === 'NONE') {
      return [
        {
          key: 'ALL',
          label: '',
          orders: list,
          totalAmount: list.reduce((a, o) => a + Number(o.total_amount), 0),
          remainingAmount: list.reduce((a, o) => a + Number(o.remaining_amount), 0),
        },
      ];
    }

    const buckets = new Map<string, PurchaseOrder[]>();
    for (const ord of list) {
      let label = '';
      if (mode === 'COUNTERPARTY') {
        label = ord.supplier_name;
      } else if (mode === 'DATE') {
        label = ord.created_at.slice(0, 10);
      } else if (mode === 'DELIVERY_STATUS') {
        label = this.deliveryLabel(ord.delivery_status);
      } else {
        label = this.paymentLabel(ord.payment_status);
      }
      const arr = buckets.get(label) ?? [];
      arr.push(ord);
      buckets.set(label, arr);
    }

    return Array.from(buckets.entries()).map(([label, items]) => ({
      key: label,
      label,
      orders: items,
      totalAmount: items.reduce((a, o) => a + Number(o.total_amount), 0),
      remainingAmount: items.reduce((a, o) => a + Number(o.remaining_amount), 0),
    }));
  });

  readonly draftSubtotal = computed(() =>
    this.draftLines().reduce(
      (acc, line) =>
        acc + computeNetLineTotal(line.unit_cost, line.quantity, line.discount_percent),
      0,
    ),
  );

  readonly draftGlobalDiscount = computed(() => {
    const sub = this.draftSubtotal();
    const pct = Math.min(100, Math.max(0, Number(this.globalDiscountPercent()) || 0));
    const fixed = Math.max(0, Number(this.globalDiscountAmount()) || 0);
    return Math.round(((sub * pct) / 100 + fixed + Number.EPSILON) * 100) / 100;
  });

  readonly draftTotal = computed(() =>
    Math.max(
      0,
      Math.round((this.draftSubtotal() - this.draftGlobalDiscount() + Number.EPSILON) * 100) / 100,
    ),
  );

  readonly draftMarginPercent = computed<number | null>(() => {
    const costTotal = this.draftTotal();
    if (costTotal <= 0) {
      return null;
    }
    const prods = this.products();
    const recalc = this._costUpdateTarget() !== 'NONE' && this._recalculateSalePrices();
    const projectedSaleTotal = this.draftLines().reduce((acc, line) => {
      if (!line.product_id) {
        return acc;
      }
      const prod = prods.find((p) => p.id === line.product_id);
      if (!prod) {
        return acc;
      }
      const qty = Math.max(0, Number(line.quantity) || 0);
      const netCost = this.effectiveLineUnitCost(line);
      const unitSale = recalc
        ? roundCommercialSalePrice(
            calculateSuggestedSalePrice(netCost, Number(prod.margin_percent)),
          )
        : Number(prod.sale_price);
      return acc + unitSale * qty;
    }, 0);
    if (projectedSaleTotal <= 0) {
      return null;
    }
    const diff = projectedSaleTotal - costTotal;
    return Math.round(((diff / projectedSaleTotal) * 100 + Number.EPSILON) * 10) / 10;
  });

  ngOnInit(): void {
    this.loadReferenceData();
    this.loadOrders();
  }

  loadReferenceData(): void {
    this.purchasesApi.listSuppliers().subscribe({
      next: (items) => {
        this.suppliers.set(items);
        if (items.length > 0 && !this.selectedSupplierId) {
          this.selectedSupplierId = items[0].id;
        }
      },
    });

    this.catalogApi.listProducts().subscribe({
      next: (prods) => this.products.set(prods),
    });

    this.cashApi.listAccounts().subscribe({
      next: (accs) => {
        this.cashAccounts.set(accs);
        if (accs.length > 0) {
          const active = accs.filter((a) => a.is_active);
          const pool = active.length > 0 ? active : accs;
          const preferredId = this.settingsApi.cachedSettings()?.default_cash_account_id;
          const defaultId =
            preferredId && pool.some((a) => a.id === preferredId) ? preferredId : pool[0].id;
          if (!this.paymentAccountId || !pool.some((a) => a.id === this.paymentAccountId)) {
            this.paymentAccountId = defaultId;
          }
          if (!this.batchCashAccountId || !pool.some((a) => a.id === this.batchCashAccountId)) {
            this.batchCashAccountId = defaultId;
          }
        }
      },
    });
  }

  loadOrders(): void {
    const filters: PurchaseOrderFilters = {};
    if (this.filterSupplierId) {
      filters.supplierId = this.filterSupplierId;
    }
    if (this.filterStatusOption !== 'ALL') {
      filters.deliveryStatus = this.filterStatusOption;
    }
    if (this.filterPaymentStatus) {
      filters.paymentStatus = this.filterPaymentStatus;
    }
    if (this.filterStartDate) {
      filters.startDate = this.filterStartDate;
    }
    if (this.filterEndDate) {
      filters.endDate = this.filterEndDate;
    }
    if (this.filterSearch.trim()) {
      filters.search = this.filterSearch.trim();
    }

    this.purchasesApi.listOrders(filters).subscribe({
      next: (list) => {
        const hideCancelled =
          this.settingsApi.cachedSettings()?.hide_cancelled_orders_by_default ?? true;
        const activeList = hideCancelled
          ? list.filter((o) => o.delivery_status !== 'CANCELLED')
          : list;
        this.orders.set(activeList);
        const visibleIds = new Set(activeList.map((o) => o.id));
        this.selectedIds.update((prev) => prev.filter((id) => visibleIds.has(id)));
      },
      error: (err: unknown) =>
        this.handleHttpError(err, 'No se pudieron cargar los pedidos de compra.'),
    });
  }

  applyDatePreset(preset: 'ALL' | 'TODAY' | 'MONTH'): void {
    this.datePreset = preset;
    const now = new Date();
    if (preset === 'ALL') {
      this.filterStartDate = '';
      this.filterEndDate = '';
    } else if (preset === 'TODAY') {
      const today = toIsoDate(now);
      this.filterStartDate = today;
      this.filterEndDate = today;
    } else {
      const firstDay = new Date(now.getFullYear(), now.getMonth(), 1);
      this.filterStartDate = toIsoDate(firstDay);
      this.filterEndDate = toIsoDate(now);
    }
    this.loadOrders();
  }

  onCustomDateChange(): void {
    this.datePreset = 'CUSTOM';
    this.loadOrders();
  }

  resetFilters(): void {
    this.filterSearch = '';
    this.filterSupplierId = '';
    this.filterStatusOption = 'ALL';
    this.filterPaymentStatus = '';
    this.filterStartDate = '';
    this.filterEndDate = '';
    this.datePreset = 'ALL';
    this.groupBy.set('NONE');
    this.loadOrders();
  }

  isSelected(orderId: string): boolean {
    return this.selectedIds().includes(orderId);
  }

  toggleSelection(orderId: string): void {
    this.selectedIds.update((prev) =>
      prev.includes(orderId) ? prev.filter((id) => id !== orderId) : [...prev, orderId],
    );
  }

  toggleSelectAll(): void {
    if (this.allVisibleSelected()) {
      this.selectedIds.set([]);
    } else {
      this.selectedIds.set(this.orders().map((o) => o.id));
    }
  }

  clearSelection(): void {
    this.selectedIds.set([]);
  }

  executeConfirmedAction(): void {
    const state = this.pendingConfirmation();
    this.pendingConfirmation.set(null);
    state?.onConfirm();
  }

  dismissConfirmation(): void {
    this.pendingConfirmation.set(null);
  }

  openNewSupplierForm(): void {
    this.editingSupplierId.set(null);
    this.newSupplierName = '';
    this.newSupplierCity = '';
    this.newSupplierTaxId = '';
    this.newSupplierTaxCondition = '';
    this.showSupplierForm.set(true);
  }

  openEditSupplierForm(sup: Supplier): void {
    this.editingSupplierId.set(sup.id);
    this.newSupplierName = sup.name;
    this.newSupplierCity = sup.city ?? '';
    this.newSupplierTaxId = sup.tax_id ?? '';
    this.newSupplierTaxCondition = sup.tax_condition ?? '';
    this.showSupplierForm.set(true);
  }

  requestDeleteSupplier(sup: Supplier): void {
    this.pendingConfirmation.set({
      title: 'Eliminar proveedor',
      message: `¿Estás seguro de que querés eliminar al proveedor "${sup.name}"?`,
      confirmLabel: 'Sí, eliminar',
      cancelLabel: 'No',
      onConfirm: () => this.onDeleteSupplier(sup),
    });
  }

  onDeleteSupplier(sup: Supplier): void {
    this.purchasesApi.deleteSupplier(sup.id).subscribe({
      next: () => {
        this.suppliers.update((prev) => prev.filter((s) => s.id !== sup.id));
        if (this.selectedSupplierId === sup.id) {
          this.selectedSupplierId = this.suppliers()[0]?.id ?? '';
        }
        if (this.filterSupplierId === sup.id) {
          this.filterSupplierId = '';
        }
        this.setFeedback(`Proveedor '${sup.name}' eliminado.`, false);
      },
      error: (err: unknown) => this.handleHttpError(err, 'No se pudo eliminar el proveedor.'),
    });
  }

  requestCancelOrder(order: PurchaseOrder): void {
    this.pendingConfirmation.set({
      title: 'Cancelar pedido de compra',
      message: `¿Estás seguro de que querés cancelar el pedido ${order.order_number} de "${order.supplier_name}"?`,
      confirmLabel: 'Sí, cancelar pedido',
      cancelLabel: 'No',
      onConfirm: () => this.onCancelOrder(order),
    });
  }

  requestDeleteOrder(order: PurchaseOrder): void {
    this.pendingConfirmation.set({
      title: 'Eliminar pedido de compra',
      message: `¿Estás seguro de que querés eliminar definitivamente el pedido ${order.order_number} de "${order.supplier_name}"? No se devolverá ni modificará el stock.`,
      confirmLabel: 'Sí, eliminar pedido',
      cancelLabel: 'No',
      onConfirm: () => this.onDeleteOrder(order),
    });
  }

  onDeleteOrder(order: PurchaseOrder): void {
    if (this.isSubmitting()) {
      return;
    }
    this.isSubmitting.set(true);
    this.purchasesApi.deleteOrder(order.id).subscribe({
      next: () => {
        this.isSubmitting.set(false);
        this.orders.update((prev) => prev.filter((o) => o.id !== order.id));
        this.selectedIds.update((prev) => prev.filter((id) => id !== order.id));
        this.selectedInvoices.update((prev) => prev.filter((inv) => inv.id !== order.id));
        this.setFeedback(
          `Pedido ${order.order_number} eliminado definitivamente (sin modificar el stock).`,
          false,
        );
      },
      error: (err: unknown) => {
        this.isSubmitting.set(false);
        this.handleHttpError(err, 'No se pudo eliminar el pedido de compra.');
      },
    });
  }

  requestBatchDeleteOrders(): void {
    const count = this.selectedIds().length;
    if (count === 0) {
      return;
    }
    this.pendingConfirmation.set({
      title: 'Eliminar pedidos de compra seleccionados',
      message: `¿Estás seguro de que querés eliminar definitivamente los ${count} pedido(s) seleccionados? No se devolverá ni modificará el stock.`,
      confirmLabel: 'Sí, eliminar seleccionados',
      cancelLabel: 'No',
      onConfirm: () => this.onBatchDeleteOrders(),
    });
  }

  onBatchDeleteOrders(): void {
    const ids = this.selectedIds();
    if (ids.length === 0 || this.isSubmitting()) {
      return;
    }
    this.isSubmitting.set(true);
    this.purchasesApi.batchDeleteOrders(ids).subscribe({
      next: (res) => {
        this.isSubmitting.set(false);
        this.clearSelection();
        this.loadOrders();
        this.setFeedback(
          `${res.deleted_count} pedido(s) de compra eliminados definitivamente (sin modificar stock).`,
          false,
        );
      },
      error: (err: unknown) => {
        this.isSubmitting.set(false);
        this.handleHttpError(err, 'No se pudieron eliminar los pedidos seleccionados.');
      },
    });
  }

  formatTaxCond(cond?: TaxCondition | null): string {
    return cond ? taxConditionLabel(cond) : '—';
  }

  onBatchConfirm(): void {
    const ids = this.selectedIds();
    if (ids.length === 0 || this.isSubmitting()) {
      return;
    }
    this.isSubmitting.set(true);
    this.purchasesApi.batchConfirmOrders(ids).subscribe({
      next: (res) => {
        this.isSubmitting.set(false);
        this.clearSelection();
        this.loadOrders();
        this.setFeedback(
          `${res.processed_count} pedido(s) de compra marcados como CONFIRMADOS.`,
          false,
        );
      },
      error: (err: unknown) => {
        this.isSubmitting.set(false);
        this.handleHttpError(err, 'No se pudieron confirmar los pedidos seleccionados.');
      },
    });
  }

  onBatchDeliver(): void {
    const ids = this.selectedIds();
    if (ids.length === 0 || this.isSubmitting()) {
      return;
    }
    this.isSubmitting.set(true);
    this.purchasesApi.batchDeliverOrders(ids).subscribe({
      next: (res) => {
        this.isSubmitting.set(false);
        this.clearSelection();
        this.loadOrders();
        this.loadReferenceData();
        this.setFeedback(
          `${res.processed_count} pedido(s) recibidos como ENTREGADOS (+Stock actualizado).`,
          false,
        );
      },
      error: (err: unknown) => {
        this.isSubmitting.set(false);
        this.handleHttpError(err, 'No se pudieron marcar como entregados.');
      },
    });
  }

  onBatchPay(): void {
    const ids = this.selectedIds();
    if (ids.length === 0 || !this.batchCashAccountId || this.isSubmitting()) {
      return;
    }
    this.isSubmitting.set(true);
    this.purchasesApi.batchPayOrders(ids, this.batchCashAccountId).subscribe({
      next: (res) => {
        this.isSubmitting.set(false);
        this.clearSelection();
        this.loadOrders();
        this.loadReferenceData();
        this.setFeedback(
          `Pago masivo registrado para ${res.processed_count} pedido(s) desde la cuenta elegida.`,
          false,
        );
      },
      error: (err: unknown) => {
        this.isSubmitting.set(false);
        this.handleHttpError(err, 'No se pudo registrar el pago masivo.');
      },
    });
  }

  onBatchPrint(): void {
    const targets = this.selectedOrders();
    if (targets.length === 0) {
      return;
    }
    this.ensureFiscalProfileIfNeeded(targets);
    this.selectedInvoices.set(targets.map((o) => this.mapOrderToInvoice(o)));
  }

  onCreateSupplier(): void {
    const clean = this.newSupplierName.trim();
    if (clean.length < 2) {
      return;
    }
    const cleanCity = this.newSupplierCity.trim() || null;
    const editId = this.editingSupplierId();
    const req$ = editId
      ? this.purchasesApi.renameSupplier(
          editId,
          clean,
          this.newSupplierTaxId.trim() || null,
          this.newSupplierTaxCondition || null,
          cleanCity,
        )
      : this.purchasesApi.createSupplier(
          clean,
          this.newSupplierTaxId.trim() || null,
          this.newSupplierTaxCondition || null,
          cleanCity,
        );

    req$.subscribe({
      next: (saved) => {
        this.suppliers.update((prev) => {
          const filtered = prev.filter((s) => s.id !== saved.id);
          return [...filtered, saved].sort((a, b) => a.name.localeCompare(b.name));
        });
        this.selectedSupplierId = saved.id;
        this.editingSupplierId.set(null);
        this.newSupplierName = '';
        this.newSupplierCity = '';
        this.newSupplierTaxId = '';
        this.newSupplierTaxCondition = '';
        this.setFeedback(
          editId ? `Proveedor '${saved.name}' actualizado.` : `Proveedor '${saved.name}' registrado.`,
          false,
        );
      },
      error: (err: unknown) => this.handleHttpError(err, 'No se pudo guardar el proveedor.'),
    });
  }

  onExportSuppliers(format: 'xlsx' | 'csv'): void {
    this.purchasesApi.exportSuppliers(format).subscribe({
      next: (blob) => {
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `proveedores_districloud.${format}`;
        link.click();
        URL.revokeObjectURL(url);
      },
      error: (err: unknown) =>
        this.handleHttpError(err, 'No se pudo exportar el listado de proveedores.'),
    });
  }

  onSupplierImportFileSelected(event: Event): void {
    const inputEl = event.target as HTMLInputElement;
    this.selectedSupplierImportFile =
      inputEl.files && inputEl.files.length > 0 ? inputEl.files[0] : null;
  }

  async onSubmitSupplierImport(): Promise<void> {
    if (!this.selectedSupplierImportFile || this.isImportingSuppliers()) {
      return;
    }
    this.isImportingSuppliers.set(true);
    try {
      const buffer = await this.selectedSupplierImportFile.arrayBuffer();
      const base64 = arrayBufferToBase64(buffer);
      this.importSuppliersFromBase64(this.selectedSupplierImportFile.name, base64);
    } catch {
      this.isImportingSuppliers.set(false);
      this.setFeedback('No se pudo leer el archivo seleccionado.', true);
    }
  }

  importSuppliersFromBase64(filename: string, contentBase64: string): void {
    this.isImportingSuppliers.set(true);
    this.purchasesApi
      .importSuppliers({
        filename,
        content_base64: contentBase64,
        update_existing: this.updateExistingSuppliersOnImport,
      })
      .subscribe({
        next: (res) => {
          this.isImportingSuppliers.set(false);
          this.selectedSupplierImportFile = null;
          this.showSupplierImport.set(false);
          this.loadReferenceData();
          this.setFeedback(
            `Importación de proveedores completada: ${res.created_count} nuevos, ${res.updated_count} actualizados y ${res.skipped_count} omitidos.`,
            false,
          );
        },
        error: (err: unknown) => {
          this.isImportingSuppliers.set(false);
          this.handleHttpError(err, 'No se pudo importar el archivo de proveedores.');
        },
      });
  }

  openNewOrderForm(): void {
    this.editingOrderId.set(null);
    this.editingOrderNumber.set('');
    this.editingOrderStatus.set('DRAFT');
    if (!this.selectedSupplierId && this.suppliers().length > 0) {
      this.selectedSupplierId = this.suppliers()[0].id;
    }
    this.draftLines.set([
      {
        product_id: '',
        quantity: 1,
        unit_cost: 0,
        discount_percent: 0,
      },
    ]);
    this.orderNotes = '';
    this.purchaseInvoiceType = 'X';
    this.globalDiscountPercent.set(0);
    this.globalDiscountAmount.set(0);
    this.costUpdateTarget = 'COST_1';
    this.recalculateSalePrices = false;
    this.linesRunwayPx.set(INITIAL_ORDER_LINES_RUNWAY_PX);
    this.lastLinesScrollTop = 0;
    this.showOrderForm.set(true);
    setTimeout(() => this.lineProductInputs()[0]?.focusInput(), 0);
  }

  openEditOrderForm(order: PurchaseOrder): void {
    this.editingOrderId.set(order.id);
    this.editingOrderNumber.set(order.order_number);
    this.editingOrderStatus.set(order.delivery_status);
    this.selectedSupplierId = order.supplier_id;
    this.purchaseInvoiceType = order.invoice_type ?? 'X';
    this.orderNotes = order.notes ?? '';
    this.globalDiscountPercent.set(Number(order.global_discount_percent));
    this.globalDiscountAmount.set(Number(order.global_discount_amount));
    this.costUpdateTarget = 'NONE';
    this.recalculateSalePrices = false;
    this.draftLines.set(
      order.lines.map((l) => ({
        product_id: l.product_id,
        quantity: l.quantity,
        unit_cost: Number(l.unit_cost),
        discount_percent: Number(l.discount_percent),
      })),
    );
    this.linesRunwayPx.set(INITIAL_ORDER_LINES_RUNWAY_PX);
    this.lastLinesScrollTop = 0;
    this.showOrderForm.set(true);
  }

  closeOrderForm(): void {
    this.showOrderForm.set(false);
    this.editingOrderId.set(null);
    this.editingOrderNumber.set('');
  }

  @HostListener('document:click')
  @HostListener('window:resize')
  @HostListener('window:scroll')
  onDocumentClick(): void {
    if (this.openActionMenuId() !== null) {
      this.openActionMenuId.set(null);
    }
  }

  @HostListener('document:keydown.escape')
  onEscapePressed(): void {
    if (this.openActionMenuId() !== null) {
      this.openActionMenuId.set(null);
      return;
    }
    if (this.pendingConfirmation()) {
      return;
    }
    if (this.payingOrder() && !this.isSubmitting()) {
      this.payingOrder.set(null);
      return;
    }
    if (this.showOrderForm() && !this.isSubmitting()) {
      this.closeOrderForm();
    }
  }

  toggleActionMenu(event: MouseEvent, orderId: string): void {
    event.stopPropagation();
    if (this.openActionMenuId() === orderId) {
      this.openActionMenuId.set(null);
      return;
    }
    this.actionMenuStyle.set(computeFloatingMenuStyle(event.currentTarget));
    this.openActionMenuId.set(orderId);
  }

  onLinesScroll(event: Event): void {
    const el = event.target;
    if (!(el instanceof HTMLElement)) {
      return;
    }
    const { nextRunway, nextScrollTop } = computeExpandedRunwayPx(
      el,
      this.linesRunwayPx(),
      this.draftLines().length,
      this.lastLinesScrollTop,
    );
    this.lastLinesScrollTop = nextScrollTop;
    if (nextRunway !== this.linesRunwayPx()) {
      this.linesRunwayPx.set(nextRunway);
    }
  }

  onOrderRowClick(order: PurchaseOrder): void {
    this.openActionMenuId.set(null);
    if (order.delivery_status === 'DRAFT' || order.delivery_status === 'CONFIRMED') {
      this.openEditOrderForm(order);
    } else {
      this.openInvoiceViewer(order);
    }
  }

  onPaymentBackdrop(event: MouseEvent): void {
    if (event.target === event.currentTarget && !this.isSubmitting()) {
      this.payingOrder.set(null);
    }
  }

  onOrderModalBackdrop(event: MouseEvent): void {
    if (event.target === event.currentTarget && !this.isSubmitting()) {
      this.closeOrderForm();
    }
  }

  onSupplierSelected(opt: PartyOption): void {
    this.selectedSupplierId = opt.id;
  }

  onQuickCreateSupplier(rawName: string): void {
    const clean = rawName.trim();
    if (clean.length < 2) {
      return;
    }
    this.purchasesApi.createSupplier(clean, null, null).subscribe({
      next: (created) => {
        this.suppliers.update((prev) =>
          [...prev, created].sort((a, b) => a.name.localeCompare(b.name)),
        );
        this.selectedSupplierId = created.id;
        this.setFeedback(`Proveedor '${created.name}' creado en línea.`, false);
      },
      error: (err: unknown) => this.handleHttpError(err, 'No se pudo crear el proveedor.'),
    });
  }

  advanceToNextLine(currentIndex: number): void {
    const nextIndex = currentIndex + 1;
    if (currentIndex >= this.draftLines().length - 1) {
      this.addDraftLine();
    }
    setTimeout(() => {
      const targetComp = this.lineProductInputs()[nextIndex];
      targetComp?.focusInput();
      scrollOrderLineIntoComfortView(
        this.linesScrollContainer()?.nativeElement,
        targetComp?.searchInputRef()?.nativeElement,
      );
    }, 0);
  }

  onLineEnter(event: Event, currentIndex: number): void {
    event.preventDefault();
    event.stopPropagation();
    this.advanceToNextLine(currentIndex);
  }

  addDraftLine(): void {
    this.draftLines.update((lines) => [
      ...lines,
      {
        product_id: '',
        quantity: 1,
        unit_cost: 0,
        discount_percent: 0,
      },
    ]);
  }

  removeDraftLine(index: number): void {
    this.draftLines.update((lines) => lines.filter((_, idx) => idx !== index));
  }

  onLineProductSelected(index: number, prod: Product): void {
    this.draftLines.update((lines) =>
      lines.map((line, idx) =>
        idx === index
          ? {
              ...line,
              product_id: prod.id,
              unit_cost: Number(prod.cost_price_1),
            }
          : line,
      ),
    );
  }

  onQuickCreateProduct(index: number, rawName: string): void {
    const clean = rawName.trim();
    if (clean.length < 2) {
      return;
    }
    const defaultMargin = Number(
      this.settingsApi.cachedSettings()?.default_margin_percent ?? 30,
    );
    this.catalogApi
      .createProduct({
        name: clean,
        code: null,
        category_id: null,
        initial_stock: 0,
        cost_price_1: 0,
        cost_price_2: null,
        margin_percent: defaultMargin,
        sale_price: 0,
      })
      .subscribe({
        next: (created) => {
          this.products.update((prev) => [created, ...prev]);
          this.onLineProductSelected(index, created);
          this.setFeedback(`Producto '${created.code} - ${created.name}' creado en línea.`, false);
        },
        error: (err: unknown) => this.handleHttpError(err, 'No se pudo crear el producto.'),
      });
  }

  updateLineField(
    index: number,
    field: 'quantity' | 'unit_cost' | 'discount_percent',
    rawValue: number,
  ): void {
    this.draftLines.update((lines) =>
      lines.map((line, idx) => (idx === index ? { ...line, [field]: Number(rawValue) } : line)),
    );
  }

  lineNetSubtotal(line: DraftPurchaseLine): number {
    return computeNetLineTotal(line.unit_cost, line.quantity, line.discount_percent);
  }

  effectiveLineUnitCost(line: DraftPurchaseLine): number {
    const unit = Math.max(0, Number(line.unit_cost) || 0);
    const discPct = Math.min(100, Math.max(0, Number(line.discount_percent) || 0));
    const afterLine = unit * (1 - discPct / 100);
    const sub = this.draftSubtotal();
    const globalRatio = sub > 0 ? this.draftTotal() / sub : 1;
    return Math.round((afterLine * globalRatio + Number.EPSILON) * 100) / 100;
  }

  hasEffectiveCostDiscount(line: DraftPurchaseLine): boolean {
    const unit = Math.round((Math.max(0, Number(line.unit_cost) || 0) + Number.EPSILON) * 100) / 100;
    return unit > 0 && this.effectiveLineUnitCost(line) < unit;
  }

  formatMarginPercent(pct: number): string {
    return Number.isInteger(pct) ? `${pct}%` : `${pct.toFixed(1)}%`;
  }

  productStock(productId: string): number {
    return this.products().find((p) => p.id === productId)?.current_stock ?? 0;
  }

  canSaveOrder(): boolean {
    if (!this.selectedSupplierId || this.draftLines().length === 0 || this.isSubmitting()) {
      return false;
    }
    if (this.draftGlobalDiscount() > this.draftSubtotal()) {
      return false;
    }
    return this.draftLines().every(
      (l) =>
        Boolean(l.product_id) &&
        Number(l.quantity) > 0 &&
        Number(l.unit_cost) >= 0 &&
        Number(l.discount_percent) >= 0 &&
        Number(l.discount_percent) <= 100,
    );
  }

  onSubmitOrder(
    initialStatus: OrderDeliveryStatus = this.defaultInitialOrderStatus(),
  ): void {
    if (!this.canSaveOrder()) {
      return;
    }
    this.isSubmitting.set(true);
    const linesPayload = this.draftLines().map((l) => ({
      product_id: l.product_id,
      quantity: Math.trunc(Number(l.quantity)),
      unit_cost: Number(l.unit_cost),
      discount_percent: Number(l.discount_percent) || 0,
    }));
    const editId = this.editingOrderId();

    if (editId) {
      this.purchasesApi
        .updateOrder(editId, {
          supplier_id: this.selectedSupplierId,
          invoice_type: this.purchaseInvoiceType,
          lines: linesPayload,
          global_discount_percent: Number(this.globalDiscountPercent()) || 0,
          global_discount_amount: Number(this.globalDiscountAmount()) || 0,
          notes: this.orderNotes.trim() || null,
          update_product_costs: this.updateProductCosts,
          cost_update_target: this.costUpdateTarget,
          recalculate_sale_prices: this.recalculateSalePrices,
        })
        .subscribe({
          next: (updated) => {
            if (initialStatus === 'CONFIRMED' && updated.delivery_status === 'DRAFT') {
              this.purchasesApi.confirmOrder(updated.id).subscribe({
                next: (confirmed) => this.finishOrderSave(confirmed, true),
                error: (err: unknown) => {
                  this.isSubmitting.set(false);
                  this.handleHttpError(err, 'Se guardó el pedido pero no se pudo confirmar.');
                },
              });
              return;
            }
            this.finishOrderSave(updated, true);
          },
          error: (err: unknown) => {
            this.isSubmitting.set(false);
            this.handleHttpError(err, 'No se pudo actualizar el pedido de compra.');
          },
        });
      return;
    }

    this.purchasesApi
      .createOrder({
        supplier_id: this.selectedSupplierId,
        initial_status: initialStatus,
        invoice_type: this.purchaseInvoiceType,
        lines: linesPayload,
        global_discount_percent: Number(this.globalDiscountPercent()) || 0,
        global_discount_amount: Number(this.globalDiscountAmount()) || 0,
        notes: this.orderNotes.trim() || null,
        update_product_costs: this.updateProductCosts,
        cost_update_target: this.costUpdateTarget,
        recalculate_sale_prices: this.recalculateSalePrices,
      })
      .subscribe({
        next: (created) => this.finishOrderSave(created, false),
        error: (err: unknown) => {
          this.isSubmitting.set(false);
          this.handleHttpError(err, 'No se pudo crear el pedido de compra.');
        },
      });
  }

  private finishOrderSave(saved: PurchaseOrder, wasEdit: boolean): void {
    this.isSubmitting.set(false);
    this.closeOrderForm();
    this.orders.update((prev) => prev.map((o) => (o.id === saved.id ? saved : o)));
    this.loadOrders();
    this.loadReferenceData();
    this.setFeedback(
      wasEdit
        ? `Pedido ${saved.order_number} actualizado correctamente.`
        : `Pedido ${saved.order_number} para '${saved.supplier_name}' registrado.`,
      false,
    );
  }

  onConfirmOrder(order: PurchaseOrder): void {
    this.purchasesApi.confirmOrder(order.id).subscribe({
      next: () => {
        this.loadOrders();
        this.setFeedback(`Pedido ${order.order_number} marcado como CONFIRMADO.`, false);
      },
      error: (err: unknown) => this.handleHttpError(err, 'No se pudo confirmar el pedido.'),
    });
  }

  onDeliverOrder(order: PurchaseOrder): void {
    this.purchasesApi.deliverOrder(order.id).subscribe({
      next: () => {
        this.loadOrders();
        this.loadReferenceData();
        this.setFeedback(
          `Pedido ${order.order_number} marcado como ENTREGADO (+Stock sumado).`,
          false,
        );
      },
      error: (err: unknown) => this.handleHttpError(err, 'No se pudo marcar como entregado.'),
    });
  }

  onCancelOrder(order: PurchaseOrder): void {
    this.purchasesApi.cancelOrder(order.id).subscribe({
      next: () => {
        this.orders.update((prev) => prev.filter((o) => o.id !== order.id));
        this.selectedIds.update((prev) => prev.filter((id) => id !== order.id));
        this.selectedInvoices.update((prev) => prev.filter((inv) => inv.id !== order.id));
        this.loadOrders();
        this.setFeedback(`Pedido ${order.order_number} cancelado y quitado del panel.`, false);
      },
      error: (err: unknown) => this.handleHttpError(err, 'No se pudo cancelar el pedido.'),
    });
  }

  openPaymentPanel(order: PurchaseOrder): void {
    this.payingOrder.set(order);
    if (!this.paymentAccountId && this.cashAccounts().length > 0) {
      this.paymentAccountId = this.cashAccounts()[0].id;
    }
    this.paymentAmount = Number(order.remaining_amount);
    this.paymentNotes = '';
  }

  onSubmitPayment(): void {
    const order = this.payingOrder();
    if (!order || !this.paymentAccountId || Number(this.paymentAmount) <= 0 || this.isSubmitting()) {
      return;
    }
    this.isSubmitting.set(true);
    this.purchasesApi
      .registerPayment(order.id, {
        cash_account_id: this.paymentAccountId,
        amount: Number(this.paymentAmount),
        description: this.paymentNotes.trim() || null,
      })
      .subscribe({
        next: () => {
          this.isSubmitting.set(false);
          this.payingOrder.set(null);
          this.loadOrders();
          this.loadReferenceData();
          this.setFeedback('Pago registrado y descontado de la caja seleccionada.', false);
        },
        error: (err: unknown) => {
          this.isSubmitting.set(false);
          this.handleHttpError(err, 'No se pudo registrar el pago.');
        },
      });
  }

  openInvoiceViewer(order: PurchaseOrder): void {
    this.ensureFiscalProfileIfNeeded([order]);
    this.selectedInvoices.set([this.mapOrderToInvoice(order)]);
  }

  deliveryLabel(status: OrderDeliveryStatus): string {
    const map: Record<OrderDeliveryStatus, string> = {
      DRAFT: 'Por confirmar',
      CONFIRMED: 'Confirmado (Por recibir)',
      DELIVERED: 'Entregado (+Stock)',
      CANCELLED: 'Cancelado',
    };
    return map[status];
  }

  paymentLabel(status: PaymentStatus): string {
    const map: Record<PaymentStatus, string> = {
      PENDING: 'Pendiente',
      PARTIAL: 'Pago Parcial',
      PAID: 'Pagado',
    };
    return map[status];
  }

  private mapOrderToInvoice(order: PurchaseOrder): InvoiceViewerData {
    const sup = this.suppliers().find((s) => s.id === order.supplier_id);
    return {
      id: order.id,
      order_number: order.order_number,
      invoice_type: order.invoice_type ?? 'X',
      counterparty_name: order.supplier_name,
      counterparty_tax_id: order.supplier_tax_id ?? sup?.tax_id ?? null,
      counterparty_tax_condition: order.supplier_tax_condition ?? sup?.tax_condition ?? null,
      counterparty_address: sup?.city ?? null,
      created_at: order.created_at,
      delivery_status: order.delivery_status,
      payment_status: order.payment_status,
      subtotal_amount: order.subtotal_amount,
      global_discount_percent: order.global_discount_percent,
      global_discount_amount: order.global_discount_amount,
      discount_amount: order.discount_amount,
      net_amount: order.net_amount,
      vat_amount: order.vat_amount,
      total_amount: order.total_amount,
      paid_amount: order.paid_amount,
      remaining_amount: order.remaining_amount,
      notes: order.notes,
      lines: order.lines.map((l) => ({
        id: l.id,
        product_code: l.product_code,
        product_name: l.product_name,
        quantity: l.quantity,
        unit_amount: l.unit_cost,
        discount_percent: l.discount_percent,
        vat_rate: l.vat_rate,
        line_total: l.line_total,
      })),
    };
  }

  private ensureFiscalProfileIfNeeded(orders: PurchaseOrder[]): void {
    if (
      this.fiscalProfile() === null &&
      orders.some((o) => o.invoice_type && o.invoice_type !== 'X')
    ) {
      this.fiscalApi.getProfile().subscribe({
        next: (prof) => this.fiscalProfile.set(prof),
      });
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
