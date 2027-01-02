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
import { Router } from '@angular/router';
import { CashApiService } from '../../core/cash/cash-api.service';
import { LogisticsApiService } from '../../core/logistics/logistics-api.service';
import { CashAccount } from '../../core/cash/cash.models';
import { CatalogApiService } from '../../core/catalog/catalog-api.service';
import { Product } from '../../core/catalog/catalog.models';
import { CommercialApiService } from '../../core/commercial/commercial-api.service';
import {
  PriceList,
  computePriceListUnitPrice,
} from '../../core/commercial/commercial.models';
import { FiscalApiService } from '../../core/fiscal/fiscal-api.service';
import {
  ArgentineInvoiceType,
  FiscalProfile,
  TaxCondition,
  taxConditionLabel,
} from '../../core/fiscal/fiscal.models';
import {
  OrderDeliveryStatus,
  OrderGroupBy,
  PaymentStatus,
} from '../../core/purchases/purchases.models';
import { PromotionsApiService } from '../../core/promotions/promotions-api.service';
import {
  Promotion,
  evaluateOrderThresholdPromotion,
  evaluateProductLinePromotion,
} from '../../core/promotions/promotions.models';
import { SalesApiService } from '../../core/sales/sales-api.service';
import {
  Customer,
  SaleOrder,
  SaleOrderFilters,
  computeNetLineTotal,
} from '../../core/sales/sales.models';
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
import { OrderStatusFilterOption } from '../purchases/purchases.component';

export interface DraftSaleLine {
  product_id: string;
  quantity: number;
  unit_price: number;
  discount_percent: number;
  is_promo_line?: boolean;
  description?: string | null;
  auto_threshold_promo?: boolean;
  unit_cost_snapshot?: number;
  manual_override?: boolean;
  promo_label?: string | null;
  promo_hint?: string | null;
}

export interface SaleOrderGroup {
  key: string;
  label: string;
  orders: SaleOrder[];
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
  selector: 'app-sales',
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
  templateUrl: './sales.component.html',
  styleUrl: './sales.component.css',
})
export class SalesComponent implements OnInit {
  private readonly salesApi = inject(SalesApiService);
  private readonly catalogApi = inject(CatalogApiService);
  private readonly cashApi = inject(CashApiService);
  private readonly fiscalApi = inject(FiscalApiService);
  private readonly settingsApi = inject(SettingsApiService);
  private readonly promotionsApi = inject(PromotionsApiService);
  private readonly commercialApi = inject(CommercialApiService);
  private readonly logisticsApi = inject(LogisticsApiService);
  private readonly router = inject(Router, { optional: true });

  readonly customers = signal<Customer[]>([]);
  readonly priceLists = signal<PriceList[]>([]);
  private priceListsRequested = false;
  readonly products = signal<Product[]>([]);
  readonly activePromotions = signal<Promotion[]>([]);
  readonly cashAccounts = signal<CashAccount[]>([]);
  readonly activeCashAccounts = computed(() =>
    this.cashAccounts().filter((a) => a.is_active),
  );
  readonly defaultInitialOrderStatus = computed<OrderDeliveryStatus>(
    () => this.settingsApi.cachedSettings()?.default_order_initial_status ?? 'DRAFT',
  );
  readonly showMarginPreview = computed(() => this.settingsApi.showOrderMarginPreview());
  readonly orders = signal<SaleOrder[]>([]);

  readonly feedback = signal<{ text: string; isError: boolean } | null>(null);
  readonly isSubmitting = signal(false);
  readonly pendingConfirmation = signal<ConfirmDialogState | null>(null);

  readonly showCustomerForm = signal(false);
  readonly editingCustomerId = signal<string | null>(null);
  customerName = '';
  customerCity = '';
  customerAddress = '';
  customerPhone = '';
  customerEmail = '';
  customerTaxId = '';
  customerTaxCondition: '' | TaxCondition = '';
  customerPriceListId = '';
  readonly fiscalProfile = signal<FiscalProfile | null>(null);

  readonly showAccountsReceivable = signal(false);
  readonly showCustomerImport = signal(false);
  readonly isImportingCustomers = signal(false);
  selectedCustomerImportFile: File | null = null;
  updateExistingCustomersOnImport = true;

  // Filtros estilo Odoo y Agrupación
  filterSearch = '';
  filterCustomerId = '';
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

  // Formulario modal de Nuevo / Editar Pedido de Venta
  readonly lineProductInputs = viewChildren(ProductAutocompleteComponent);
  readonly linesScrollContainer = viewChild<ElementRef<HTMLElement>>('linesScrollContainer');
  readonly linesRunwayPx = signal<number>(INITIAL_ORDER_LINES_RUNWAY_PX);
  private lastLinesScrollTop = 0;
  readonly showOrderForm = signal(false);
  readonly editingOrderId = signal<string | null>(null);
  readonly editingOrderNumber = signal<string>('');
  readonly editingOrderStatus = signal<OrderDeliveryStatus>('DRAFT');
  selectedCustomerId = '';
  forceComprobanteX = false;
  orderNotes = '';
  readonly globalDiscountPercent = signal<number>(0);
  readonly globalDiscountAmount = signal<number>(0);
  readonly manualGlobalDiscount = signal<boolean>(false);
  readonly thresholdPromoDismissed = signal<boolean>(false);
  readonly draftLines = signal<DraftSaleLine[]>([]);

  // Panel de cobro individual (+Caja / Cuenta Corriente)
  readonly collectingOrder = signal<SaleOrder | null>(null);
  collectionAccountId = '';
  collectionAmount = 0;
  collectionNotes = '';

  // Visor de impresión (1 o N facturas seleccionadas)
  readonly selectedInvoices = signal<InvoiceViewerData[]>([]);

  readonly totalReceivable = computed(() =>
    this.customers().reduce((acc, c) => acc + Number(c.pending_balance), 0),
  );

  readonly customersWithDebt = computed(() =>
    this.customers().filter((c) => Number(c.pending_balance) > 0),
  );

  readonly customerOptions = computed<PartyOption[]>(() =>
    this.customers().map((c) => ({
      id: c.id,
      name: c.name,
      tax_id: c.tax_id,
      detail: [c.city, c.phone || c.address].filter(Boolean).join(' • ') || null,
    })),
  );

  readonly customerSorter = createTableSorter<
    Customer,
    'name' | 'tax_id' | 'tax_condition' | 'city' | 'contact' | 'pending_balance'
  >(
    {
      name: (a, b, f) => compareText(a.name, b.name) * f,
      tax_id: (a, b, f) => compareText(a.tax_id, b.tax_id) * f,
      tax_condition: (a, b, f) =>
        compareText(this.formatTaxCond(a.tax_condition), this.formatTaxCond(b.tax_condition)) * f,
      city: (a, b, f) => compareText(a.city, b.city) * f,
      contact: (a, b, f) =>
        compareText(a.phone || a.address || a.email, b.phone || b.address || b.email) * f,
      pending_balance: (a, b, f) => compareNumber(a.pending_balance, b.pending_balance) * f,
    },
    (a, b) => compareText(a.name, b.name),
  );

  readonly sortedCustomers = computed(() => this.customerSorter.sort(this.customers()));

  readonly orderSorter = createTableSorter<
    SaleOrder,
    | 'order_number'
    | 'created_at'
    | 'customer_name'
    | 'delivery_status'
    | 'payment_status'
    | 'total_amount'
    | 'paid_amount'
    | 'remaining_amount'
  >(
    {
      order_number: (a, b, f) => compareText(a.order_number, b.order_number) * f,
      created_at: (a, b, f) => compareText(a.created_at, b.created_at) * f,
      customer_name: (a, b, f) => compareText(a.customer_name, b.customer_name) * f,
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

  readonly orderGroups = computed<SaleOrderGroup[]>(() => {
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

    const buckets = new Map<string, SaleOrder[]>();
    for (const ord of list) {
      let label = '';
      if (mode === 'COUNTERPARTY') {
        label = ord.customer_name;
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

  readonly regularLinesSubtotal = computed(() =>
    this.draftLines().reduce((acc, line) => {
      if (line.is_promo_line) {
        return acc;
      }
      return acc + computeNetLineTotal(line.unit_price, line.quantity, line.discount_percent);
    }, 0),
  );

  readonly draftSubtotal = computed(() =>
    this.draftLines().reduce((acc, line) => acc + this.lineNetSubtotal(line), 0),
  );

  readonly draftGlobalDiscount = computed(() => {
    const sub = Math.max(0, this.draftSubtotal());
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

  readonly draftCostTotal = computed(() => {
    const prods = this.products();
    return this.draftLines().reduce((acc, line) => {
      if (line.is_promo_line || !line.product_id) {
        return acc;
      }
      const qty = Math.max(0, Number(line.quantity) || 0);
      const prod = prods.find((p) => p.id === line.product_id);
      const unitCost =
        line.unit_cost_snapshot !== undefined
          ? line.unit_cost_snapshot
          : Number(prod?.cost_price_1 ?? 0);
      return acc + unitCost * qty;
    }, 0);
  });

  readonly draftMarginPercent = computed<number | null>(() => {
    const sale = this.draftTotal();
    if (sale <= 0) {
      return null;
    }
    const diff = sale - this.draftCostTotal();
    return Math.round(((diff / sale) * 100 + Number.EPSILON) * 10) / 10;
  });

  readonly dismissedThresholdPromo = computed<Promotion | null>(() => {
    if (!this.thresholdPromoDismissed()) {
      return null;
    }
    return evaluateOrderThresholdPromotion(
      this.regularLinesSubtotal(),
      this.activePromotions(),
    );
  });

  ngOnInit(): void {
    this.loadReferenceData();
    this.loadPromotions();
    this.loadOrders();
  }

  loadPromotions(): void {
    this.promotionsApi.listPromotions(true).subscribe({
      next: (items) => this.activePromotions.set(items),
    });
  }

  loadReferenceData(): void {
    this.salesApi.listCustomers().subscribe({
      next: (items) => {
        this.customers.set(items);
        if (items.length > 0 && !this.selectedCustomerId) {
          this.selectedCustomerId = items[0].id;
        }
        if (items.some((c) => Boolean(c.price_list_id))) {
          this.ensurePriceListsLoaded();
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
          if (!this.collectionAccountId || !pool.some((a) => a.id === this.collectionAccountId)) {
            this.collectionAccountId = defaultId;
          }
          if (!this.batchCashAccountId || !pool.some((a) => a.id === this.batchCashAccountId)) {
            this.batchCashAccountId = defaultId;
          }
        }
      },
    });
  }

  loadOrders(): void {
    const filters: SaleOrderFilters = {};
    if (this.filterCustomerId) {
      filters.customerId = this.filterCustomerId;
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

    this.salesApi.listOrders(filters).subscribe({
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
        this.handleHttpError(err, 'No se pudieron cargar los pedidos de venta.'),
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
    this.filterCustomerId = '';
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

  requestDeleteCustomer(cust: Customer): void {
    this.pendingConfirmation.set({
      title: 'Eliminar cliente',
      message: `¿Estás seguro de que querés eliminar al cliente "${cust.name}"?`,
      confirmLabel: 'Sí, eliminar',
      cancelLabel: 'No',
      onConfirm: () => this.onDeleteCustomer(cust),
    });
  }

  onDeleteCustomer(cust: Customer): void {
    this.salesApi.deleteCustomer(cust.id).subscribe({
      next: () => {
        this.customers.update((prev) => prev.filter((c) => c.id !== cust.id));
        if (this.selectedCustomerId === cust.id) {
          this.selectedCustomerId = this.customers()[0]?.id ?? '';
        }
        if (this.filterCustomerId === cust.id) {
          this.filterCustomerId = '';
        }
        this.setFeedback(`Cliente '${cust.name}' eliminado.`, false);
      },
      error: (err: unknown) => this.handleHttpError(err, 'No se pudo eliminar el cliente.'),
    });
  }

  requestCancelOrder(order: SaleOrder): void {
    this.pendingConfirmation.set({
      title: 'Cancelar pedido de venta',
      message: `¿Estás seguro de que querés cancelar el pedido ${order.order_number} de "${order.customer_name}"?`,
      confirmLabel: 'Sí, cancelar pedido',
      cancelLabel: 'No',
      onConfirm: () => this.onCancelOrder(order),
    });
  }

  requestDeleteOrder(order: SaleOrder): void {
    this.pendingConfirmation.set({
      title: 'Eliminar pedido de venta',
      message: `¿Estás seguro de que querés eliminar definitivamente el pedido ${order.order_number} de "${order.customer_name}"? No se devolverá ni modificará el stock.`,
      confirmLabel: 'Sí, eliminar pedido',
      cancelLabel: 'No',
      onConfirm: () => this.onDeleteOrder(order),
    });
  }

  onDeleteOrder(order: SaleOrder): void {
    if (this.isSubmitting()) {
      return;
    }
    this.isSubmitting.set(true);
    this.salesApi.deleteOrder(order.id).subscribe({
      next: () => {
        this.isSubmitting.set(false);
        this.orders.update((prev) => prev.filter((o) => o.id !== order.id));
        this.selectedIds.update((prev) => prev.filter((id) => id !== order.id));
        this.selectedInvoices.update((prev) => prev.filter((inv) => inv.id !== order.id));
        this.loadReferenceData();
        this.setFeedback(
          `Pedido ${order.order_number} eliminado definitivamente (sin modificar el stock).`,
          false,
        );
      },
      error: (err: unknown) => {
        this.isSubmitting.set(false);
        this.handleHttpError(err, 'No se pudo eliminar el pedido de venta.');
      },
    });
  }

  requestBatchDeleteOrders(): void {
    const count = this.selectedIds().length;
    if (count === 0) {
      return;
    }
    this.pendingConfirmation.set({
      title: 'Eliminar pedidos de venta seleccionados',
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
    this.salesApi.batchDeleteOrders(ids).subscribe({
      next: (res) => {
        this.isSubmitting.set(false);
        this.clearSelection();
        this.loadOrders();
        this.loadReferenceData();
        if (res.skipped.length > 0) {
          this.setFeedback(
            `Se eliminaron ${res.deleted_count} pedido(s) sin devolver stock. Omitidos con CAE fiscal: ${res.skipped.join(', ')}.`,
            false,
          );
        } else {
          this.setFeedback(
            `${res.deleted_count} pedido(s) de venta eliminados definitivamente (sin modificar stock).`,
            false,
          );
        }
      },
      error: (err: unknown) => {
        this.isSubmitting.set(false);
        this.handleHttpError(err, 'No se pudieron eliminar los pedidos seleccionados.');
      },
    });
  }

  onBatchConfirm(): void {
    const ids = this.selectedIds();
    if (ids.length === 0 || this.isSubmitting()) {
      return;
    }
    this.isSubmitting.set(true);
    this.salesApi.batchConfirmOrders(ids).subscribe({
      next: (res) => {
        this.isSubmitting.set(false);
        this.clearSelection();
        this.loadOrders();
        this.setFeedback(
          `${res.processed_count} pedido(s) de venta marcados como CONFIRMADOS.`,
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
    this.salesApi.batchDeliverOrders(ids).subscribe({
      next: (res) => {
        this.isSubmitting.set(false);
        this.clearSelection();
        this.loadOrders();
        this.loadReferenceData();
        this.setFeedback(
          `${res.processed_count} pedido(s) marcados como ENTREGADOS (-Stock descontado).`,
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
    this.salesApi.batchPayOrders(ids, this.batchCashAccountId).subscribe({
      next: (res) => {
        this.isSubmitting.set(false);
        this.clearSelection();
        this.loadOrders();
        this.loadReferenceData();
        this.setFeedback(
          `Cobro masivo registrado para ${res.processed_count} pedido(s) en la caja elegida.`,
          false,
        );
      },
      error: (err: unknown) => {
        this.isSubmitting.set(false);
        this.handleHttpError(err, 'No se pudo registrar el cobro masivo.');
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

  openSelectedInLogistics(tab: 'picking' | 'route'): void {
    const ids = this.selectedIds();
    if (ids.length === 0) {
      return;
    }
    this.logisticsApi.prepareLaunch(tab, ids);
    void this.router?.navigate(['/logistica']);
  }

  openNewCustomerForm(): void {
    this.editingCustomerId.set(null);
    this.customerName = '';
    this.customerCity = '';
    this.customerAddress = '';
    this.customerPhone = '';
    this.customerEmail = '';
    this.customerTaxId = '';
    this.customerTaxCondition = '';
    this.customerPriceListId = '';
    this.showCustomerForm.set(true);
  }

  toggleCustomerFormFromToolbar(): void {
    if (this.showCustomerForm()) {
      this.showCustomerForm.set(false);
    } else {
      this.ensurePriceListsLoaded();
      this.openNewCustomerForm();
    }
  }

  ensurePriceListsLoaded(): void {
    if (this.priceListsRequested) {
      return;
    }
    this.priceListsRequested = true;
    this.commercialApi.listPriceLists(true).subscribe({
      next: (lists) => this.priceLists.set(lists),
      error: () => {
        this.priceListsRequested = false;
      },
    });
  }

  private activeCustomerPriceList(): PriceList | null {
    const cust = this.customers().find((c) => c.id === this.selectedCustomerId);
    if (!cust?.price_list_id) {
      return null;
    }
    return (
      this.priceLists().find((pl) => pl.id === cust.price_list_id && pl.is_active) ?? null
    );
  }

  private evaluateLineWithPromosAndPriceList(
    prod: Product,
    quantity: number,
  ): {
    unitPrice: number;
    discountPercent: number;
    appliedLabel: string | null;
    hintLabel: string | null;
  } {
    const promos = this.activePromotions();
    const evaluated = evaluateProductLinePromotion(prod, quantity, promos);
    const pl = this.activeCustomerPriceList();
    if (!pl) {
      return evaluated;
    }
    const plPrice = computePriceListUnitPrice(Number(prod.sale_price) || 0, pl);
    if (evaluated.appliedLabel) {
      const promoNet = evaluated.unitPrice * (1 - (evaluated.discountPercent || 0) / 100);
      if (promoNet <= plPrice) {
        return evaluated;
      }
    }
    return {
      unitPrice: plPrice,
      discountPercent: 0,
      appliedLabel: `Lista ${pl.name}`,
      hintLabel: evaluated.hintLabel,
    };
  }

  openEditCustomerForm(cust: Customer): void {
    this.ensurePriceListsLoaded();
    this.editingCustomerId.set(cust.id);
    this.customerName = cust.name;
    this.customerCity = cust.city ?? '';
    this.customerAddress = cust.address ?? '';
    this.customerPhone = cust.phone ?? '';
    this.customerEmail = cust.email ?? '';
    this.customerTaxId = cust.tax_id ?? '';
    this.customerTaxCondition = cust.tax_condition ?? '';
    this.customerPriceListId = cust.price_list_id ?? '';
    this.showCustomerForm.set(true);
  }

  onCreateCustomer(): void {
    const cleanName = this.customerName.trim();
    if (cleanName.length < 2) {
      return;
    }
    const payload = {
      name: cleanName,
      city: this.customerCity.trim() || null,
      address: this.customerAddress.trim() || null,
      phone: this.customerPhone.trim() || null,
      email: this.customerEmail.trim() || null,
      tax_id: this.customerTaxId.trim() || null,
      tax_condition: this.customerTaxCondition || null,
      price_list_id: this.customerPriceListId || null,
    };
    const editId = this.editingCustomerId();
    const req$ = editId
      ? this.salesApi.updateCustomer(editId, payload)
      : this.salesApi.createCustomer(payload);

    req$.subscribe({
      next: (saved) => {
        this.customers.update((prev) => {
          const filtered = prev.filter((c) => c.id !== saved.id);
          return [...filtered, saved].sort((a, b) => a.name.localeCompare(b.name));
        });
        this.selectedCustomerId = saved.id;
        this.openNewCustomerForm();
        this.showCustomerForm.set(false);
        this.setFeedback(
          editId ? `Cliente '${saved.name}' actualizado.` : `Cliente '${saved.name}' registrado.`,
          false,
        );
      },
      error: (err: unknown) => this.handleHttpError(err, 'No se pudo guardar el cliente.'),
    });
  }

  openNewOrderForm(): void {
    this.editingOrderId.set(null);
    this.editingOrderNumber.set('');
    this.editingOrderStatus.set('DRAFT');
    if (!this.selectedCustomerId && this.customers().length > 0) {
      this.selectedCustomerId = this.customers()[0].id;
    }
    this.draftLines.set([
      {
        product_id: '',
        quantity: 1,
        unit_price: 0,
        discount_percent: 0,
      },
    ]);
    this.orderNotes = '';
    this.forceComprobanteX = false;
    this.globalDiscountPercent.set(0);
    this.globalDiscountAmount.set(0);
    this.manualGlobalDiscount.set(false);
    this.thresholdPromoDismissed.set(false);
    this.linesRunwayPx.set(INITIAL_ORDER_LINES_RUNWAY_PX);
    this.lastLinesScrollTop = 0;
    this.showOrderForm.set(true);
    setTimeout(() => this.lineProductInputs()[0]?.focusInput(), 0);
  }

  openEditOrderForm(order: SaleOrder): void {
    this.editingOrderId.set(order.id);
    this.editingOrderNumber.set(order.order_number);
    this.editingOrderStatus.set(order.delivery_status);
    this.selectedCustomerId = order.customer_id;
    this.forceComprobanteX = false;
    this.orderNotes = order.notes ?? '';
    this.globalDiscountPercent.set(Number(order.global_discount_percent));
    this.globalDiscountAmount.set(Number(order.global_discount_amount));
    this.manualGlobalDiscount.set(true);
    this.thresholdPromoDismissed.set(false);
    this.draftLines.set(
      order.lines.map((l) => ({
        product_id: l.product_id ?? '',
        is_promo_line: Boolean(l.is_promo_line),
        description: l.description ?? (l.is_promo_line ? l.product_name : null),
        quantity: l.quantity,
        unit_price: Number(l.unit_price),
        discount_percent: Number(l.discount_percent),
        unit_cost_snapshot: Number(l.unit_cost_snapshot),
        manual_override: true,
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
    if (this.collectingOrder() && !this.isSubmitting()) {
      this.collectingOrder.set(null);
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

  onOrderRowClick(order: SaleOrder): void {
    this.openActionMenuId.set(null);
    if (
      (order.delivery_status === 'DRAFT' || order.delivery_status === 'CONFIRMED') &&
      !order.cae
    ) {
      this.openEditOrderForm(order);
    } else {
      this.openInvoiceViewer(order);
    }
  }

  onCollectionBackdrop(event: MouseEvent): void {
    if (event.target === event.currentTarget && !this.isSubmitting()) {
      this.collectingOrder.set(null);
    }
  }

  onOrderModalBackdrop(event: MouseEvent): void {
    if (event.target === event.currentTarget && !this.isSubmitting()) {
      this.closeOrderForm();
    }
  }

  onCustomerSelected(opt: PartyOption): void {
    this.selectedCustomerId = opt.id;
    const prods = this.products();
    this.draftLines.update((lines) =>
      lines.map((line) => {
        if (!line.product_id || line.manual_override) {
          return line;
        }
        const prod = prods.find((p) => p.id === line.product_id);
        if (!prod) {
          return line;
        }
        const evaluated = this.evaluateLineWithPromosAndPriceList(prod, line.quantity);
        return {
          ...line,
          unit_price: evaluated.unitPrice,
          discount_percent: evaluated.discountPercent,
          promo_label: evaluated.appliedLabel,
          promo_hint: evaluated.hintLabel,
        };
      }),
    );
  }

  onQuickCreateCustomer(rawName: string): void {
    const clean = rawName.trim();
    if (clean.length < 2) {
      return;
    }
    this.salesApi
      .createCustomer({
        name: clean,
        address: null,
        phone: null,
        email: null,
      })
      .subscribe({
        next: (created) => {
          this.customers.update((prev) =>
            [...prev, created].sort((a, b) => a.name.localeCompare(b.name)),
          );
          this.selectedCustomerId = created.id;
          this.setFeedback(`Cliente '${created.name}' creado en línea.`, false);
        },
        error: (err: unknown) => this.handleHttpError(err, 'No se pudo crear el cliente.'),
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
        unit_price: 0,
        discount_percent: 0,
      },
    ]);
  }

  removeDraftLine(index: number): void {
    const removed = this.draftLines()[index];
    if (removed?.is_promo_line) {
      this.thresholdPromoDismissed.set(true);
    }
    this.draftLines.update((lines) => lines.filter((_, idx) => idx !== index));
    this.syncOrderThresholdPromotion();
  }

  onLineProductSelected(index: number, prod: Product): void {
    this.draftLines.update((lines) =>
      lines.map((line, idx) => {
        if (idx !== index) {
          return line;
        }
        const evaluated = this.evaluateLineWithPromosAndPriceList(prod, line.quantity);
        return {
          ...line,
          product_id: prod.id,
          unit_price: evaluated.unitPrice,
          discount_percent: evaluated.discountPercent,
          unit_cost_snapshot: Number(prod.cost_price_1),
          manual_override: false,
          promo_label: evaluated.appliedLabel,
          promo_hint: evaluated.hintLabel,
        };
      }),
    );
    this.syncOrderThresholdPromotion();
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
    field: 'quantity' | 'unit_price' | 'discount_percent',
    rawValue: number,
  ): void {
    const numVal = Number(rawValue);
    const prods = this.products();

    this.draftLines.update((lines) =>
      lines.map((line, idx) => {
        if (idx !== index) {
          return line;
        }
        if (field === 'quantity' && line.product_id && !line.manual_override) {
          const prod = prods.find((p) => p.id === line.product_id);
          if (prod) {
            const evaluated = this.evaluateLineWithPromosAndPriceList(prod, numVal);
            return {
              ...line,
              quantity: numVal,
              unit_price: evaluated.unitPrice,
              discount_percent: evaluated.discountPercent,
              promo_label: evaluated.appliedLabel,
              promo_hint: evaluated.hintLabel,
            };
          }
        }
        if (field === 'unit_price' || field === 'discount_percent') {
          return {
            ...line,
            [field]: numVal,
            manual_override: true,
            promo_label: null,
          };
        }
        return { ...line, [field]: numVal };
      }),
    );
    this.syncOrderThresholdPromotion();
  }

  onManualGlobalDiscountPercent(rawValue: number): void {
    this.manualGlobalDiscount.set(true);
    this.globalDiscountPercent.set(Number(rawValue) || 0);
  }

  dismissThresholdPromo(): void {
    this.thresholdPromoDismissed.set(true);
    this.draftLines.update((lines) => lines.filter((l) => !l.auto_threshold_promo));
  }

  reapplyThresholdPromo(): void {
    this.thresholdPromoDismissed.set(false);
    this.syncOrderThresholdPromotion();
  }

  updatePromoLineDescription(index: number, desc: string): void {
    this.draftLines.update((lines) =>
      lines.map((l, idx) => (idx === index ? { ...l, description: desc } : l)),
    );
  }

  updatePromoLinePrice(index: number, rawPrice: number): void {
    const val = Number(rawPrice) || 0;
    this.draftLines.update((lines) =>
      lines.map((l, idx) =>
        idx === index ? { ...l, unit_price: val, auto_threshold_promo: false } : l,
      ),
    );
  }

  private syncOrderThresholdPromotion(): void {
    if (this.editingOrderId()) {
      return;
    }
    if (this.thresholdPromoDismissed()) {
      this.draftLines.update((lines) => lines.filter((l) => !l.auto_threshold_promo));
      return;
    }
    const baseSubtotal = this.regularLinesSubtotal();
    const promo = evaluateOrderThresholdPromotion(baseSubtotal, this.activePromotions());
    if (!promo) {
      this.draftLines.update((lines) => lines.filter((l) => !l.auto_threshold_promo));
      return;
    }
    const pct = Number(promo.discount_percent ?? 0);
    const discAmount = Math.round(((baseSubtotal * pct) / 100 + Number.EPSILON) * 100) / 100;
    if (discAmount <= 0) {
      return;
    }
    const promoDesc = `Promo: ${promo.name} (-${promo.discount_percent}%)`;
    this.draftLines.update((lines) => {
      const existingIdx = lines.findIndex((l) => l.auto_threshold_promo);
      const promoLine: DraftSaleLine = {
        product_id: '',
        is_promo_line: true,
        auto_threshold_promo: true,
        description: promoDesc,
        quantity: 1,
        unit_price: -discAmount,
        discount_percent: 0,
      };
      if (existingIdx >= 0) {
        return lines.map((l, idx) => (idx === existingIdx ? promoLine : l));
      }
      return [...lines, promoLine];
    });
  }

  lineNetSubtotal(line: DraftSaleLine): number {
    if (line.is_promo_line) {
      const qty = Math.max(1, Number(line.quantity) || 1);
      return Math.round(((Number(line.unit_price) || 0) * qty + Number.EPSILON) * 100) / 100;
    }
    return computeNetLineTotal(line.unit_price, line.quantity, line.discount_percent);
  }

  formatMarginPercent(pct: number): string {
    return Number.isInteger(pct) ? `${pct}%` : `${pct.toFixed(1)}%`;
  }

  productStock(productId: string): number {
    return this.products().find((p) => p.id === productId)?.current_stock ?? 0;
  }

  canSaveOrder(): boolean {
    if (!this.selectedCustomerId || this.draftLines().length === 0 || this.isSubmitting()) {
      return false;
    }
    if (!this.draftLines().some((l) => !l.is_promo_line && Boolean(l.product_id))) {
      return false;
    }
    if (this.draftGlobalDiscount() > Math.max(0, this.draftSubtotal()) || this.draftTotal() < 0) {
      return false;
    }
    return this.draftLines().every((l) => {
      if (l.is_promo_line) {
        return Boolean(l.description && l.description.trim().length >= 2) && Number(l.quantity) > 0;
      }
      return (
        Boolean(l.product_id) &&
        Number(l.quantity) > 0 &&
        Number(l.unit_price) >= 0 &&
        Number(l.discount_percent) >= 0 &&
        Number(l.discount_percent) <= 100
      );
    });
  }

  onSubmitOrder(
    initialStatus: OrderDeliveryStatus = this.defaultInitialOrderStatus(),
  ): void {
    if (!this.canSaveOrder()) {
      return;
    }
    this.isSubmitting.set(true);
    const linesPayload = this.draftLines().map((l) =>
      l.is_promo_line
        ? {
            product_id: null,
            is_promo_line: true,
            description: (l.description ?? 'Promoción').trim(),
            quantity: Math.trunc(Number(l.quantity)) || 1,
            unit_price: Number(l.unit_price),
            discount_percent: 0,
          }
        : {
            product_id: l.product_id,
            is_promo_line: false,
            description: l.description?.trim() || null,
            quantity: Math.trunc(Number(l.quantity)),
            unit_price: Number(l.unit_price),
            discount_percent: Number(l.discount_percent) || 0,
          },
    );
    const editId = this.editingOrderId();

    if (editId) {
      this.salesApi
        .updateOrder(editId, {
          customer_id: this.selectedCustomerId,
          force_comprobante_x: this.forceComprobanteX,
          lines: linesPayload,
          global_discount_percent: Number(this.globalDiscountPercent()) || 0,
          global_discount_amount: Number(this.globalDiscountAmount()) || 0,
          notes: this.orderNotes.trim() || null,
        })
        .subscribe({
          next: (updated) => {
            if (initialStatus === 'CONFIRMED' && updated.delivery_status === 'DRAFT') {
              this.salesApi.confirmOrder(updated.id).subscribe({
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
            this.handleHttpError(err, 'No se pudo actualizar el pedido de venta.');
          },
        });
      return;
    }

    this.salesApi
      .createOrder({
        customer_id: this.selectedCustomerId,
        initial_status: initialStatus,
        force_comprobante_x: this.forceComprobanteX,
        lines: linesPayload,
        global_discount_percent: Number(this.globalDiscountPercent()) || 0,
        global_discount_amount: Number(this.globalDiscountAmount()) || 0,
        notes: this.orderNotes.trim() || null,
      })
      .subscribe({
        next: (created) => this.finishOrderSave(created, false),
        error: (err: unknown) => {
          this.isSubmitting.set(false);
          this.handleHttpError(err, 'No se pudo crear el pedido de venta.');
        },
      });
  }

  private finishOrderSave(saved: SaleOrder, wasEdit: boolean): void {
    this.isSubmitting.set(false);
    this.closeOrderForm();
    this.orders.update((prev) => prev.map((o) => (o.id === saved.id ? saved : o)));
    this.loadOrders();
    this.loadReferenceData();
    this.setFeedback(
      wasEdit
        ? `Pedido ${saved.order_number} actualizado correctamente.`
        : `Pedido ${saved.order_number} para '${saved.customer_name}' registrado.`,
      false,
    );
  }

  onConfirmOrder(order: SaleOrder): void {
    this.salesApi.confirmOrder(order.id).subscribe({
      next: () => {
        this.loadOrders();
        this.setFeedback(`Pedido ${order.order_number} marcado como CONFIRMADO.`, false);
      },
      error: (err: unknown) => this.handleHttpError(err, 'No se pudo confirmar el pedido.'),
    });
  }

  onDeliverOrder(order: SaleOrder): void {
    this.salesApi.deliverOrder(order.id).subscribe({
      next: () => {
        this.loadOrders();
        this.loadReferenceData();
        this.setFeedback(
          `Pedido ${order.order_number} entregado a '${order.customer_name}' (-Stock descontado).`,
          false,
        );
      },
      error: (err: unknown) => this.handleHttpError(err, 'No se pudo marcar como entregado.'),
    });
  }

  onCancelOrder(order: SaleOrder): void {
    this.salesApi.cancelOrder(order.id).subscribe({
      next: () => {
        this.orders.update((prev) => prev.filter((o) => o.id !== order.id));
        this.selectedIds.update((prev) => prev.filter((id) => id !== order.id));
        this.selectedInvoices.update((prev) => prev.filter((inv) => inv.id !== order.id));
        this.loadOrders();
        this.loadReferenceData();
        this.setFeedback(`Pedido ${order.order_number} cancelado y quitado del panel.`, false);
      },
      error: (err: unknown) => this.handleHttpError(err, 'No se pudo cancelar el pedido.'),
    });
  }

  openCollectionPanel(order: SaleOrder): void {
    this.collectingOrder.set(order);
    if (!this.collectionAccountId && this.cashAccounts().length > 0) {
      this.collectionAccountId = this.cashAccounts()[0].id;
    }
    this.collectionAmount = Number(order.remaining_amount);
    this.collectionNotes = '';
  }

  onSubmitCollection(): void {
    const order = this.collectingOrder();
    if (
      !order ||
      !this.collectionAccountId ||
      Number(this.collectionAmount) <= 0 ||
      this.isSubmitting()
    ) {
      return;
    }
    this.isSubmitting.set(true);
    this.salesApi
      .registerPayment(order.id, {
        cash_account_id: this.collectionAccountId,
        amount: Number(this.collectionAmount),
        description: this.collectionNotes.trim() || null,
      })
      .subscribe({
        next: () => {
          this.isSubmitting.set(false);
          this.collectingOrder.set(null);
          this.loadOrders();
          this.loadReferenceData();
          this.setFeedback('Cobro registrado e ingresado en la caja seleccionada.', false);
        },
        error: (err: unknown) => {
          this.isSubmitting.set(false);
          this.handleHttpError(err, 'No se pudo registrar el cobro.');
        },
      });
  }

  openInvoiceViewer(order: SaleOrder): void {
    this.ensureFiscalProfileIfNeeded([order]);
    this.selectedInvoices.set([this.mapOrderToInvoice(order)]);
  }

  onAuthorizeArcaById(orderId: string): void {
    const target = this.orders().find((o) => o.id === orderId);
    if (target) {
      this.onAuthorizeArca(target);
    }
  }

  onAuthorizeArca(order: SaleOrder): void {
    if (this.isSubmitting()) {
      return;
    }
    this.isSubmitting.set(true);
    this.salesApi.authorizeOrderInArca(order.id).subscribe({
      next: (updated) => {
        this.isSubmitting.set(false);
        this.orders.update((prev) => prev.map((o) => (o.id === updated.id ? updated : o)));
        this.ensureFiscalProfileIfNeeded([updated]);
        if (this.selectedInvoices().some((inv) => inv.id === updated.id)) {
          this.selectedInvoices.update((prev) =>
            prev.map((inv) => (inv.id === updated.id ? this.mapOrderToInvoice(updated) : inv)),
          );
        }
        this.setFeedback(
          `CAE ${updated.cae} autorizado en ARCA para el pedido ${updated.order_number}.`,
          false,
        );
      },
      error: (err: unknown) => {
        this.isSubmitting.set(false);
        this.handleHttpError(err, 'No se pudo autorizar el comprobante en ARCA.');
      },
    });
  }

  formatTaxCond(cond?: TaxCondition | null): string {
    return cond ? taxConditionLabel(cond) : '—';
  }

  invoiceBadgeLabel(type?: ArgentineInvoiceType): string {
    if (type === 'FACTURA_A') return 'Fact. A';
    if (type === 'FACTURA_B') return 'Fact. B';
    if (type === 'FACTURA_C') return 'Fact. C';
    return 'X';
  }

  deliveryLabel(status: OrderDeliveryStatus): string {
    const map: Record<OrderDeliveryStatus, string> = {
      DRAFT: 'Por confirmar',
      CONFIRMED: 'Confirmado (Por entregar)',
      DELIVERED: 'Entregado (-Stock)',
      CANCELLED: 'Cancelado',
    };
    return map[status];
  }

  paymentLabel(status: PaymentStatus): string {
    const map: Record<PaymentStatus, string> = {
      PENDING: 'En Cta. Cte. (Debe)',
      PARTIAL: 'Pago Parcial',
      PAID: 'Cobrado',
    };
    return map[status];
  }

  onExportCustomers(format: 'xlsx' | 'csv'): void {
    this.salesApi.exportCustomers(format).subscribe({
      next: (blob) => {
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `clientes_districloud.${format}`;
        link.click();
        URL.revokeObjectURL(url);
      },
      error: (err: unknown) =>
        this.handleHttpError(err, 'No se pudo exportar el listado de clientes.'),
    });
  }

  onCustomerImportFileSelected(event: Event): void {
    const inputEl = event.target as HTMLInputElement;
    this.selectedCustomerImportFile =
      inputEl.files && inputEl.files.length > 0 ? inputEl.files[0] : null;
  }

  async onSubmitCustomerImport(): Promise<void> {
    if (!this.selectedCustomerImportFile || this.isImportingCustomers()) {
      return;
    }
    this.isImportingCustomers.set(true);
    try {
      const buffer = await this.selectedCustomerImportFile.arrayBuffer();
      const base64 = arrayBufferToBase64(buffer);
      this.importCustomersFromBase64(this.selectedCustomerImportFile.name, base64);
    } catch {
      this.isImportingCustomers.set(false);
      this.setFeedback('No se pudo leer el archivo seleccionado.', true);
    }
  }

  importCustomersFromBase64(filename: string, contentBase64: string): void {
    this.isImportingCustomers.set(true);
    this.salesApi
      .importCustomers({
        filename,
        content_base64: contentBase64,
        update_existing: this.updateExistingCustomersOnImport,
      })
      .subscribe({
        next: (res) => {
          this.isImportingCustomers.set(false);
          this.selectedCustomerImportFile = null;
          this.showCustomerImport.set(false);
          this.loadReferenceData();
          this.setFeedback(
            `Importación de clientes completada: ${res.created_count} nuevos, ${res.updated_count} actualizados y ${res.skipped_count} omitidos.`,
            false,
          );
        },
        error: (err: unknown) => {
          this.isImportingCustomers.set(false);
          this.handleHttpError(err, 'No se pudo importar el archivo de clientes.');
        },
      });
  }

  private mapOrderToInvoice(order: SaleOrder): InvoiceViewerData {
    const cust = this.customers().find((c) => c.id === order.customer_id);
    const fullAddr = [cust?.address, cust?.city].filter(Boolean).join(', ') || null;
    return {
      id: order.id,
      order_number: order.order_number,
      invoice_type: order.invoice_type ?? 'X',
      fiscal_voucher_number: order.fiscal_voucher_number ?? null,
      cae: order.cae ?? null,
      cae_due_date: order.cae_due_date ?? null,
      arca_qr_url: order.arca_qr_url ?? null,
      counterparty_name: order.customer_name,
      counterparty_tax_id: order.customer_tax_id ?? cust?.tax_id ?? null,
      counterparty_tax_condition: order.customer_tax_condition ?? cust?.tax_condition ?? null,
      counterparty_address: fullAddr,
      counterparty_phone: cust?.phone ?? null,
      account_balance: cust?.pending_balance ?? order.remaining_amount,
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
        unit_amount: l.unit_price,
        discount_percent: l.discount_percent,
        vat_rate: l.vat_rate,
        line_total: l.line_total,
      })),
    };
  }

  private ensureFiscalProfileIfNeeded(orders: SaleOrder[]): void {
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
