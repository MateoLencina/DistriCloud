import { CurrencyPipe, DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { CashApiService } from '../../core/cash/cash-api.service';
import { CashAccount } from '../../core/cash/cash.models';
import { CatalogApiService } from '../../core/catalog/catalog-api.service';
import { Product } from '../../core/catalog/catalog.models';
import { OrderDeliveryStatus, PaymentStatus } from '../../core/purchases/purchases.models';
import { SalesApiService } from '../../core/sales/sales-api.service';
import { Customer, SaleOrder, computeNetLineTotal } from '../../core/sales/sales.models';
import {
  InvoiceViewerData,
  OrderInvoiceViewerComponent,
} from '../../shared/order-invoice-viewer.component';
import { StockAvailabilityBadgeComponent } from '../../shared/stock-availability-badge.component';

export interface DraftSaleLine {
  product_id: string;
  quantity: number;
  unit_price: number;
  discount_percent: number;
}

@Component({
  selector: 'app-sales',
  imports: [
    FormsModule,
    CurrencyPipe,
    DatePipe,
    StockAvailabilityBadgeComponent,
    OrderInvoiceViewerComponent,
  ],
  templateUrl: './sales.component.html',
  styleUrl: './sales.component.css',
})
export class SalesComponent implements OnInit {
  private readonly salesApi = inject(SalesApiService);
  private readonly catalogApi = inject(CatalogApiService);
  private readonly cashApi = inject(CashApiService);

  readonly customers = signal<Customer[]>([]);
  readonly products = signal<Product[]>([]);
  readonly cashAccounts = signal<CashAccount[]>([]);
  readonly orders = signal<SaleOrder[]>([]);

  readonly feedback = signal<{ text: string; isError: boolean } | null>(null);
  readonly isSubmitting = signal(false);

  // Alta / edicion de cliente (solo nombre obligatorio; direccion, tel y email opcionales)
  readonly showCustomerForm = signal(false);
  customerName = '';
  customerAddress = '';
  customerPhone = '';
  customerEmail = '';

  // Vista rapida de cartera de Cuentas Corrientes
  readonly showAccountsReceivable = signal(false);

  // Filtros
  filterCustomerId = '';
  filterDeliveryStatus: '' | OrderDeliveryStatus = '';

  // Formulario de nuevo pedido de venta
  readonly showOrderForm = signal(false);
  selectedCustomerId = '';
  orderNotes = '';
  readonly globalDiscountPercent = signal<number>(0);
  readonly globalDiscountAmount = signal<number>(0);
  readonly draftLines = signal<DraftSaleLine[]>([]);

  // Panel de cobro (+Caja / Cuenta Corriente)
  readonly collectingOrder = signal<SaleOrder | null>(null);
  collectionAccountId = '';
  collectionAmount = 0;
  collectionNotes = '';

  // Visor de factura configurable
  readonly selectedInvoice = signal<InvoiceViewerData | null>(null);

  readonly totalReceivable = computed(() =>
    this.customers().reduce((acc, c) => acc + Number(c.pending_balance), 0),
  );

  readonly customersWithDebt = computed(() =>
    this.customers().filter((c) => Number(c.pending_balance) > 0),
  );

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
        if (accs.length > 0 && !this.collectionAccountId) {
          this.collectionAccountId = accs[0].id;
        }
      },
    });
  }

  loadOrders(): void {
    this.salesApi
      .listOrders({
        customerId: this.filterCustomerId || undefined,
        deliveryStatus: this.filterDeliveryStatus || undefined,
      })
      .subscribe({
        next: (list) => this.orders.set(list),
        error: () => this.setFeedback('No se pudieron cargar los pedidos de venta.', true),
      });
  }

  onCreateCustomer(): void {
    const cleanName = this.customerName.trim();
    if (cleanName.length < 2) {
      return;
    }
    this.salesApi
      .createCustomer({
        name: cleanName,
        address: this.customerAddress.trim() || null,
        phone: this.customerPhone.trim() || null,
        email: this.customerEmail.trim() || null,
      })
      .subscribe({
        next: (created) => {
          this.customers.update((prev) =>
            [...prev, created].sort((a, b) => a.name.localeCompare(b.name)),
          );
          this.selectedCustomerId = created.id;
          this.customerName = '';
          this.customerAddress = '';
          this.customerPhone = '';
          this.customerEmail = '';
          this.showCustomerForm.set(false);
          this.setFeedback(`Cliente '${created.name}' registrado.`, false);
        },
        error: (err: unknown) => this.handleHttpError(err, 'No se pudo registrar el cliente.'),
      });
  }

  openNewOrderForm(): void {
    if (!this.selectedCustomerId && this.customers().length > 0) {
      this.selectedCustomerId = this.customers()[0].id;
    }
    const firstProd = this.products()[0];
    this.draftLines.set([
      {
        product_id: firstProd?.id ?? '',
        quantity: 1,
        unit_price: firstProd ? Number(firstProd.sale_price) : 0,
        discount_percent: 0,
      },
    ]);
    this.orderNotes = '';
    this.globalDiscountPercent.set(0);
    this.globalDiscountAmount.set(0);
    this.showOrderForm.set(true);
  }

  addDraftLine(): void {
    const firstProd = this.products()[0];
    this.draftLines.update((lines) => [
      ...lines,
      {
        product_id: firstProd?.id ?? '',
        quantity: 1,
        unit_price: firstProd ? Number(firstProd.sale_price) : 0,
        discount_percent: 0,
      },
    ]);
  }

  removeDraftLine(index: number): void {
    this.draftLines.update((lines) => lines.filter((_, idx) => idx !== index));
  }

  onLineProductChange(index: number, productId: string): void {
    const prod = this.products().find((p) => p.id === productId);
    this.draftLines.update((lines) =>
      lines.map((line, idx) =>
        idx === index
          ? {
              ...line,
              product_id: productId,
              unit_price: prod ? Number(prod.sale_price) : line.unit_price,
            }
          : line,
      ),
    );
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

  onSubmitOrder(): void {
    if (!this.canSaveOrder()) {
      return;
    }
    this.isSubmitting.set(true);
    this.salesApi
      .createOrder({
        customer_id: this.selectedCustomerId,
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
          this.setFeedback(`Pedido de venta para '${created.customer_name}' confirmado.`, false);
        },
        error: (err: unknown) => {
          this.isSubmitting.set(false);
          this.handleHttpError(err, 'No se pudo crear el pedido de venta.');
        },
      });
  }

  onDeliverOrder(order: SaleOrder): void {
    this.salesApi.deliverOrder(order.id).subscribe({
      next: () => {
        this.loadOrders();
        this.loadReferenceData();
        this.setFeedback(
          `Pedido entregado a '${order.customer_name}' (-Stock descontado).`,
          false,
        );
      },
      error: (err: unknown) => this.handleHttpError(err, 'No se pudo marcar como entregado.'),
    });
  }

  onCancelOrder(order: SaleOrder): void {
    this.salesApi.cancelOrder(order.id).subscribe({
      next: () => {
        this.loadOrders();
        this.loadReferenceData();
        this.setFeedback('Pedido de venta cancelado.', false);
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
    this.selectedInvoice.set({
      id: order.id,
      counterparty_name: order.customer_name,
      created_at: order.created_at,
      delivery_status: order.delivery_status,
      payment_status: order.payment_status,
      subtotal_amount: order.subtotal_amount,
      global_discount_percent: order.global_discount_percent,
      global_discount_amount: order.global_discount_amount,
      discount_amount: order.discount_amount,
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
        line_total: l.line_total,
      })),
    });
  }

  deliveryLabel(status: OrderDeliveryStatus): string {
    const map: Record<OrderDeliveryStatus, string> = {
      CONFIRMED: 'Confirmado (Para repartir)',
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

  private handleHttpError(err: unknown, fallback: string): void {
    const detail =
      err instanceof HttpErrorResponse && err.error?.detail ? String(err.error.detail) : fallback;
    this.setFeedback(detail, true);
  }

  private setFeedback(text: string, isError: boolean): void {
    this.feedback.set({ text, isError });
  }
}
