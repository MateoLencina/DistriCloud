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
import {
  OrderDeliveryStatus,
  OrderGroupBy,
  PaymentStatus,
} from '../../core/purchases/purchases.models';
import { SalesApiService } from '../../core/sales/sales-api.service';
import {
  Customer,
  SaleOrder,
  SaleOrderFilters,
  computeNetLineTotal,
} from '../../core/sales/sales.models';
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
import { OrderStatusFilterOption } from '../purchases/purchases.component';

export interface DraftSaleLine {
  product_id: string;
  quantity: number;
  unit_price: number;
  discount_percent: number;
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

@Component({
  selector: 'app-sales',
  imports: [
    FormsModule,
    CurrencyPipe,
    DatePipe,
    ConfirmDialogComponent,
    StockAvailabilityBadgeComponent,
    OrderInvoiceViewerComponent,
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

  readonly customers = signal<Customer[]>([]);
  readonly products = signal<Product[]>([]);
  readonly cashAccounts = signal<CashAccount[]>([]);
  readonly orders = signal<SaleOrder[]>([]);

  readonly feedback = signal<{ text: string; isError: boolean } | null>(null);
  readonly isSubmitting = signal(false);
  readonly pendingConfirmation = signal<ConfirmDialogState | null>(null);

  readonly showCustomerForm = signal(false);
  readonly editingCustomerId = signal<string | null>(null);
  customerName = '';
  customerAddress = '';
  customerPhone = '';
  customerEmail = '';
  customerTaxId = '';
  customerTaxCondition: '' | TaxCondition = '';
  readonly fiscalProfile = signal<FiscalProfile | null>(null);

  readonly showAccountsReceivable = signal(false);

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
  batchCashAccountId = '';

  // Formulario de nuevo pedido de venta
  readonly showOrderForm = signal(false);
  selectedCustomerId = '';
  forceComprobanteX = false;
  orderNotes = '';
  readonly globalDiscountPercent = signal<number>(0);
  readonly globalDiscountAmount = signal<number>(0);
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

  readonly orderGroups = computed<SaleOrderGroup[]>(() => {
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

  readonly draftSubtotal = computed(() =>
    this.draftLines().reduce(
      (acc, line) =>
        acc + computeNetLineTotal(line.unit_price, line.quantity, line.discount_percent),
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
    this.salesApi.listCustomers().subscribe({
      next: (items) => {
        this.customers.set(items);
        if (items.length > 0 && !this.selectedCustomerId) {
          this.selectedCustomerId = items[0].id;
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
          if (!this.collectionAccountId) {
            this.collectionAccountId = accs[0].id;
          }
          if (!this.batchCashAccountId) {
            this.batchCashAccountId = accs[0].id;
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
        const activeList = list.filter((o) => o.delivery_status !== 'CANCELLED');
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

  openNewCustomerForm(): void {
    this.editingCustomerId.set(null);
    this.customerName = '';
    this.customerAddress = '';
    this.customerPhone = '';
    this.customerEmail = '';
    this.customerTaxId = '';
    this.customerTaxCondition = '';
    this.showCustomerForm.set(true);
  }

  openEditCustomerForm(cust: Customer): void {
    this.editingCustomerId.set(cust.id);
    this.customerName = cust.name;
    this.customerAddress = cust.address ?? '';
    this.customerPhone = cust.phone ?? '';
    this.customerEmail = cust.email ?? '';
    this.customerTaxId = cust.tax_id ?? '';
    this.customerTaxCondition = cust.tax_condition ?? '';
    this.showCustomerForm.set(true);
  }

  onCreateCustomer(): void {
    const cleanName = this.customerName.trim();
    if (cleanName.length < 2) {
      return;
    }
    const payload = {
      name: cleanName,
      address: this.customerAddress.trim() || null,
      phone: this.customerPhone.trim() || null,
      email: this.customerEmail.trim() || null,
      tax_id: this.customerTaxId.trim() || null,
      tax_condition: this.customerTaxCondition || null,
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
    this.showOrderForm.set(true);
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
    this.draftLines.update((lines) => lines.filter((_, idx) => idx !== index));
  }

  onLineProductSelected(index: number, prod: Product): void {
    this.draftLines.update((lines) =>
      lines.map((line, idx) =>
        idx === index
          ? {
              ...line,
              product_id: prod.id,
              unit_price: Number(prod.sale_price),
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
    field: 'quantity' | 'unit_price' | 'discount_percent',
    rawValue: number,
  ): void {
    this.draftLines.update((lines) =>
      lines.map((line, idx) => (idx === index ? { ...line, [field]: Number(rawValue) } : line)),
    );
  }

  lineNetSubtotal(line: DraftSaleLine): number {
    return computeNetLineTotal(line.unit_price, line.quantity, line.discount_percent);
  }

  productStock(productId: string): number {
    return this.products().find((p) => p.id === productId)?.current_stock ?? 0;
  }

  canSaveOrder(): boolean {
    if (!this.selectedCustomerId || this.draftLines().length === 0 || this.isSubmitting()) {
      return false;
    }
    if (this.draftGlobalDiscount() > this.draftSubtotal()) {
      return false;
    }
    return this.draftLines().every(
      (l) =>
        Boolean(l.product_id) &&
        Number(l.quantity) > 0 &&
        Number(l.unit_price) >= 0 &&
        Number(l.discount_percent) >= 0 &&
        Number(l.discount_percent) <= 100,
    );
  }

  onSubmitOrder(initialStatus: OrderDeliveryStatus = 'DRAFT'): void {
    if (!this.canSaveOrder()) {
      return;
    }
    this.isSubmitting.set(true);
    this.salesApi
      .createOrder({
        customer_id: this.selectedCustomerId,
        initial_status: initialStatus,
        force_comprobante_x: this.forceComprobanteX,
        lines: this.draftLines().map((l) => ({
          product_id: l.product_id,
          quantity: Math.trunc(Number(l.quantity)),
          unit_price: Number(l.unit_price),
          discount_percent: Number(l.discount_percent) || 0,
        })),
        global_discount_percent: Number(this.globalDiscountPercent()) || 0,
        global_discount_amount: Number(this.globalDiscountAmount()) || 0,
        notes: this.orderNotes.trim() || null,
      })
      .subscribe({
        next: (created) => {
          this.isSubmitting.set(false);
          this.showOrderForm.set(false);
          this.loadOrders();
          this.loadReferenceData();
          this.setFeedback(
            `Pedido ${created.order_number} para '${created.customer_name}' registrado.`,
            false,
          );
        },
        error: (err: unknown) => {
          this.isSubmitting.set(false);
          this.handleHttpError(err, 'No se pudo crear el pedido de venta.');
        },
      });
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

  private mapOrderToInvoice(order: SaleOrder): InvoiceViewerData {
    return {
      id: order.id,
      order_number: order.order_number,
      invoice_type: order.invoice_type ?? 'X',
      fiscal_voucher_number: order.fiscal_voucher_number ?? null,
      cae: order.cae ?? null,
      cae_due_date: order.cae_due_date ?? null,
      arca_qr_url: order.arca_qr_url ?? null,
      counterparty_name: order.customer_name,
      counterparty_tax_id: order.customer_tax_id ?? null,
      counterparty_tax_condition: order.customer_tax_condition ?? null,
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
