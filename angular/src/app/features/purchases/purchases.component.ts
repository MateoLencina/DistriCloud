import { CurrencyPipe, DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { CashApiService } from '../../core/cash/cash-api.service';
import { CashAccount } from '../../core/cash/cash.models';
import { CatalogApiService } from '../../core/catalog/catalog-api.service';
import { Product } from '../../core/catalog/catalog.models';
import { FiscalApiService } from '../../core/fiscal/fiscal-api.service';
import {
  ArgentineInvoiceType,
  FiscalProfile,
  TaxCondition,
  taxConditionLabel,
} from '../../core/fiscal/fiscal.models';
import { PurchasesApiService } from '../../core/purchases/purchases-api.service';
import {
  OrderDeliveryStatus,
  OrderGroupBy,
  PaymentStatus,
  PurchaseOrder,
  PurchaseOrderFilters,
  Supplier,
} from '../../core/purchases/purchases.models';
import { computeNetLineTotal } from '../../core/sales/sales.models';
import {
  ConfirmDialogComponent,
  ConfirmDialogState,
} from '../../shared/confirm-dialog.component';
import {
  InvoiceViewerData,
  OrderInvoiceViewerComponent,
} from '../../shared/order-invoice-viewer.component';
import { ProductAutocompleteComponent } from '../../shared/product-autocomplete.component';
import { StockAvailabilityBadgeComponent } from '../../shared/stock-availability-badge.component';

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

@Component({
  selector: 'app-purchases',
  imports: [
    FormsModule,
    CurrencyPipe,
    DatePipe,
    ConfirmDialogComponent,
    StockAvailabilityBadgeComponent,
    OrderInvoiceViewerComponent,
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

  readonly suppliers = signal<Supplier[]>([]);
  readonly products = signal<Product[]>([]);
  readonly cashAccounts = signal<CashAccount[]>([]);
  readonly orders = signal<PurchaseOrder[]>([]);

  readonly feedback = signal<{ text: string; isError: boolean } | null>(null);
  readonly isSubmitting = signal(false);
  readonly pendingConfirmation = signal<ConfirmDialogState | null>(null);

  readonly showSupplierForm = signal(false);
  readonly editingSupplierId = signal<string | null>(null);
  newSupplierName = '';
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
  batchCashAccountId = '';

  readonly showOrderForm = signal(false);
  selectedSupplierId = '';
  purchaseInvoiceType: ArgentineInvoiceType = 'X';
  orderNotes = '';
  readonly globalDiscountPercent = signal<number>(0);
  readonly globalDiscountAmount = signal<number>(0);
  updateProductCosts = true;
  recalculateSalePrices = false;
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

  readonly orderGroups = computed<PurchaseOrderGroup[]>(() => {
    const list = this.orders();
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
          if (!this.paymentAccountId) {
            this.paymentAccountId = accs[0].id;
          }
          if (!this.batchCashAccountId) {
            this.batchCashAccountId = accs[0].id;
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
        const activeList = list.filter((o) => o.delivery_status !== 'CANCELLED');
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
    this.newSupplierTaxId = '';
    this.newSupplierTaxCondition = '';
    this.showSupplierForm.set(true);
  }

  openEditSupplierForm(sup: Supplier): void {
    this.editingSupplierId.set(sup.id);
    this.newSupplierName = sup.name;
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
    const editId = this.editingSupplierId();
    const req$ = editId
      ? this.purchasesApi.renameSupplier(
          editId,
          clean,
          this.newSupplierTaxId.trim() || null,
          this.newSupplierTaxCondition || null,
        )
      : this.purchasesApi.createSupplier(
          clean,
          this.newSupplierTaxId.trim() || null,
          this.newSupplierTaxCondition || null,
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

  openNewOrderForm(): void {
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
    this.updateProductCosts = true;
    this.recalculateSalePrices = false;
    this.showOrderForm.set(true);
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
    this.catalogApi
      .createProduct({
        name: clean,
        code: null,
        category_id: null,
        initial_stock: 0,
        cost_price_1: 0,
        cost_price_2: null,
        margin_percent: 30,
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

  onSubmitOrder(initialStatus: OrderDeliveryStatus = 'DRAFT'): void {
    if (!this.canSaveOrder()) {
      return;
    }
    this.isSubmitting.set(true);
    this.purchasesApi
      .createOrder({
        supplier_id: this.selectedSupplierId,
        initial_status: initialStatus,
        invoice_type: this.purchaseInvoiceType,
        lines: this.draftLines().map((l) => ({
          product_id: l.product_id,
          quantity: Math.trunc(Number(l.quantity)),
          unit_cost: Number(l.unit_cost),
          discount_percent: Number(l.discount_percent) || 0,
        })),
        global_discount_percent: Number(this.globalDiscountPercent()) || 0,
        global_discount_amount: Number(this.globalDiscountAmount()) || 0,
        notes: this.orderNotes.trim() || null,
        update_product_costs: this.updateProductCosts,
        recalculate_sale_prices: this.recalculateSalePrices,
      })
      .subscribe({
        next: (created) => {
          this.isSubmitting.set(false);
          this.showOrderForm.set(false);
          this.loadOrders();
          this.loadReferenceData();
          this.setFeedback(
            `Pedido ${created.order_number} para '${created.supplier_name}' registrado.`,
            false,
          );
        },
        error: (err: unknown) => {
          this.isSubmitting.set(false);
          this.handleHttpError(err, 'No se pudo crear el pedido de compra.');
        },
      });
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
    return {
      id: order.id,
      order_number: order.order_number,
      invoice_type: order.invoice_type ?? 'X',
      counterparty_name: order.supplier_name,
      counterparty_tax_id: order.supplier_tax_id ?? null,
      counterparty_tax_condition: order.supplier_tax_condition ?? null,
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
