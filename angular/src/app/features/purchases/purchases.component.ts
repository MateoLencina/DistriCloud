import { CurrencyPipe, DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { CashApiService } from '../../core/cash/cash-api.service';
import { CashAccount } from '../../core/cash/cash.models';
import { CatalogApiService } from '../../core/catalog/catalog-api.service';
import { Product } from '../../core/catalog/catalog.models';
import { PurchasesApiService } from '../../core/purchases/purchases-api.service';
import {
  OrderDeliveryStatus,
  PaymentStatus,
  PurchaseOrder,
  Supplier,
} from '../../core/purchases/purchases.models';

export interface DraftPurchaseLine {
  product_id: string;
  quantity: number;
  unit_cost: number;
}

@Component({
  selector: 'app-purchases',
  imports: [FormsModule, CurrencyPipe, DatePipe],
  templateUrl: './purchases.component.html',
  styleUrl: './purchases.component.css',
})
export class PurchasesComponent implements OnInit {
  private readonly purchasesApi = inject(PurchasesApiService);
  private readonly catalogApi = inject(CatalogApiService);
  private readonly cashApi = inject(CashApiService);

  readonly suppliers = signal<Supplier[]>([]);
  readonly products = signal<Product[]>([]);
  readonly cashAccounts = signal<CashAccount[]>([]);
  readonly orders = signal<PurchaseOrder[]>([]);

  readonly feedback = signal<{ text: string; isError: boolean } | null>(null);
  readonly isSubmitting = signal(false);

  // Alta rapida de proveedor (solo nombre)
  readonly showSupplierForm = signal(false);
  newSupplierName = '';

  // Filtros de pedidos
  filterSupplierId = '';
  filterDeliveryStatus: '' | OrderDeliveryStatus = '';

  // Formulario de nuevo pedido de compra
  readonly showOrderForm = signal(false);
  selectedSupplierId = '';
  orderNotes = '';
  updateProductCosts = true;
  recalculateSalePrices = false;
  readonly draftLines = signal<DraftPurchaseLine[]>([]);

  // Panel de registro de pago sobre un pedido
  readonly payingOrder = signal<PurchaseOrder | null>(null);
  paymentAccountId = '';
  paymentAmount = 0;
  paymentNotes = '';

  readonly totalSupplierDebt = computed(() =>
    this.orders()
      .filter((o) => o.delivery_status !== 'CANCELLED')
      .reduce((acc, o) => acc + Number(o.remaining_amount), 0),
  );

  readonly draftTotal = computed(() =>
    this.draftLines().reduce(
      (acc, line) => acc + Math.max(0, Number(line.quantity) || 0) * Math.max(0, Number(line.unit_cost) || 0),
      0,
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
        if (accs.length > 0 && !this.paymentAccountId) {
          this.paymentAccountId = accs[0].id;
        }
      },
    });
  }

  loadOrders(): void {
    this.purchasesApi
      .listOrders({
        supplierId: this.filterSupplierId || undefined,
        deliveryStatus: this.filterDeliveryStatus || undefined,
      })
      .subscribe({
        next: (list) => this.orders.set(list),
        error: () => this.setFeedback('No se pudieron cargar los pedidos de compra.', true),
      });
  }

  onCreateSupplier(): void {
    const clean = this.newSupplierName.trim();
    if (clean.length < 2) {
      return;
    }
    this.purchasesApi.createSupplier(clean).subscribe({
      next: (created) => {
        this.suppliers.update((prev) =>
          [...prev, created].sort((a, b) => a.name.localeCompare(b.name)),
        );
        this.selectedSupplierId = created.id;
        this.newSupplierName = '';
        this.showSupplierForm.set(false);
        this.setFeedback(`Proveedor '${created.name}' registrado.`, false);
      },
      error: (err: unknown) => this.handleHttpError(err, 'No se pudo registrar el proveedor.'),
    });
  }

  openNewOrderForm(): void {
    if (!this.selectedSupplierId && this.suppliers().length > 0) {
      this.selectedSupplierId = this.suppliers()[0].id;
    }
    const firstProd = this.products()[0];
    this.draftLines.set([
      {
        product_id: firstProd?.id ?? '',
        quantity: 1,
        unit_cost: firstProd ? Number(firstProd.cost_price_1) : 0,
      },
    ]);
    this.orderNotes = '';
    this.updateProductCosts = true;
    this.recalculateSalePrices = false;
    this.showOrderForm.set(true);
  }

  addDraftLine(): void {
    const firstProd = this.products()[0];
    this.draftLines.update((lines) => [
      ...lines,
      {
        product_id: firstProd?.id ?? '',
        quantity: 1,
        unit_cost: firstProd ? Number(firstProd.cost_price_1) : 0,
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
              unit_cost: prod ? Number(prod.cost_price_1) : line.unit_cost,
            }
          : line,
      ),
    );
  }

  updateLineField(index: number, field: 'quantity' | 'unit_cost', rawValue: number): void {
    this.draftLines.update((lines) =>
      lines.map((line, idx) => (idx === index ? { ...line, [field]: Number(rawValue) } : line)),
    );
  }

  canSaveOrder(): boolean {
    if (!this.selectedSupplierId || this.draftLines().length === 0 || this.isSubmitting()) {
      return false;
    }
    return this.draftLines().every(
      (l) => Boolean(l.product_id) && Number(l.quantity) > 0 && Number(l.unit_cost) >= 0,
    );
  }

  onSubmitOrder(): void {
    if (!this.canSaveOrder()) {
      return;
    }
    this.isSubmitting.set(true);
    this.purchasesApi
      .createOrder({
        supplier_id: this.selectedSupplierId,
        lines: this.draftLines().map((l) => ({
          product_id: l.product_id,
          quantity: Math.trunc(Number(l.quantity)),
          unit_cost: Number(l.unit_cost),
        })),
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
            `Pedido de compra a '${created.supplier_name}' confirmado.`,
            false,
          );
        },
        error: (err: unknown) => {
          this.isSubmitting.set(false);
          this.handleHttpError(err, 'No se pudo crear el pedido de compra.');
        },
      });
  }

  onDeliverOrder(order: PurchaseOrder): void {
    this.purchasesApi.deliverOrder(order.id).subscribe({
      next: () => {
        this.loadOrders();
        this.setFeedback(
          `Mercadería de '${order.supplier_name}' marcada como ENTREGADA (+Stock sumado).`,
          false,
        );
      },
      error: (err: unknown) => this.handleHttpError(err, 'No se pudo marcar como entregado.'),
    });
  }

  onCancelOrder(order: PurchaseOrder): void {
    this.purchasesApi.cancelOrder(order.id).subscribe({
      next: () => {
        this.loadOrders();
        this.setFeedback('Pedido de compra cancelado.', false);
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
          this.setFeedback('Pago registrado y descontado de la caja seleccionada.', false);
        },
        error: (err: unknown) => {
          this.isSubmitting.set(false);
          this.handleHttpError(err, 'No se pudo registrar el pago.');
        },
      });
  }

  deliveryLabel(status: OrderDeliveryStatus): string {
    const map: Record<OrderDeliveryStatus, string> = {
      CONFIRMED: 'Confirmado (En espera)',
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

  private handleHttpError(err: unknown, fallback: string): void {
    const detail =
      err instanceof HttpErrorResponse && err.error?.detail ? String(err.error.detail) : fallback;
    this.setFeedback(detail, true);
  }

  private setFeedback(text: string, isError: boolean): void {
    this.feedback.set({ text, isError });
  }
}
