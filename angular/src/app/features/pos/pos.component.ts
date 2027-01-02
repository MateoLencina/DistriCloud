import { CurrencyPipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { CashApiService } from '../../core/cash/cash-api.service';
import { CashAccount } from '../../core/cash/cash.models';
import { CatalogApiService } from '../../core/catalog/catalog-api.service';
import { Category, Product } from '../../core/catalog/catalog.models';
import { CommercialApiService } from '../../core/commercial/commercial-api.service';
import {
  PosCheckoutResponse,
  PriceList,
  computePriceListUnitPrice,
} from '../../core/commercial/commercial.models';
import { PromotionsApiService } from '../../core/promotions/promotions-api.service';
import { Promotion, evaluateProductLinePromotion } from '../../core/promotions/promotions.models';
import { SalesApiService } from '../../core/sales/sales-api.service';
import { Customer, SaleOrder, computeNetLineTotal } from '../../core/sales/sales.models';
import { SettingsApiService } from '../../core/settings/settings-api.service';
import {
  InvoiceViewerData,
  OrderInvoiceViewerComponent,
} from '../../shared/order-invoice-viewer.component';

export interface PosCartItem {
  product: Product;
  quantity: number;
  unitPrice: number;
  discountPercent: number;
  manualPrice: boolean;
  promoLabel: string | null;
}

@Component({
  selector: 'app-pos',
  imports: [FormsModule, CurrencyPipe, OrderInvoiceViewerComponent],
  templateUrl: './pos.component.html',
  styleUrl: './pos.component.css',
})
export class PosComponent implements OnInit {
  private readonly catalogApi = inject(CatalogApiService);
  private readonly salesApi = inject(SalesApiService);
  private readonly cashApi = inject(CashApiService);
  private readonly promotionsApi = inject(PromotionsApiService);
  private readonly commercialApi = inject(CommercialApiService);
  private readonly settingsApi = inject(SettingsApiService);

  readonly categories = signal<Category[]>([]);
  readonly products = signal<Product[]>([]);
  readonly customers = signal<Customer[]>([]);
  readonly cashAccounts = signal<CashAccount[]>([]);
  readonly priceLists = signal<PriceList[]>([]);
  readonly activePromotions = signal<Promotion[]>([]);

  readonly searchQuery = signal('');
  readonly selectedCategoryId = signal('');
  readonly selectedCustomerId = signal('');
  readonly selectedCashAccountId = signal('');
  readonly globalDiscountPercent = signal<number>(0);
  readonly tenderedInput = signal<string>('');
  posNotes = '';

  readonly cart = signal<PosCartItem[]>([]);
  readonly isSubmitting = signal(false);
  readonly feedback = signal<{ text: string; isError: boolean } | null>(null);
  readonly lastCheckout = signal<PosCheckoutResponse | null>(null);
  readonly ticketInvoice = signal<InvoiceViewerData | null>(null);

  readonly activeCashAccounts = computed(() =>
    this.cashAccounts().filter((a) => a.is_active),
  );

  readonly selectedCustomer = computed<Customer | null>(() => {
    const cid = this.selectedCustomerId();
    if (!cid) return null;
    return this.customers().find((c) => c.id === cid) ?? null;
  });

  readonly activePriceList = computed<PriceList | null>(() => {
    const cust = this.selectedCustomer();
    if (!cust?.price_list_id) return null;
    return (
      this.priceLists().find((pl) => pl.id === cust.price_list_id && pl.is_active) ?? null
    );
  });

  readonly filteredProducts = computed<Product[]>(() => {
    const q = this.searchQuery().trim().toLowerCase();
    const catId = this.selectedCategoryId();
    return this.products()
      .filter((p) => {
        if (!p.is_active) return false;
        if (catId && p.category_id !== catId) return false;
        if (q) {
          const hay = `${p.code} ${p.name} ${p.category_name}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      })
      .slice(0, 60);
  });

  readonly cartUnitsCount = computed<number>(() =>
    this.cart().reduce((acc, item) => acc + (Number(item.quantity) || 0), 0),
  );

  readonly cartSubtotal = computed<number>(() =>
    this.cart().reduce(
      (acc, item) =>
        acc + computeNetLineTotal(item.unitPrice, item.quantity, item.discountPercent),
      0,
    ),
  );

  readonly cartDiscountAmount = computed<number>(() => {
    const sub = this.cartSubtotal();
    const pct = Math.min(100, Math.max(0, Number(this.globalDiscountPercent()) || 0));
    return Math.round(((sub * pct) / 100 + Number.EPSILON) * 100) / 100;
  });

  readonly cartTotal = computed<number>(() =>
    Math.max(0, Math.round((this.cartSubtotal() - this.cartDiscountAmount()) * 100) / 100),
  );

  readonly isOnAccountSale = computed<boolean>(
    () => this.selectedCashAccountId() === 'ON_ACCOUNT',
  );

  readonly tenderedNumeric = computed<number>(() => {
    const raw = String(this.tenderedInput() ?? '').trim();
    if (!raw) return this.cartTotal();
    const num = Number(raw);
    return Number.isFinite(num) && num >= 0 ? num : 0;
  });

  readonly projectedChange = computed<number>(() => {
    if (this.isOnAccountSale()) return 0;
    const total = this.cartTotal();
    const handed = this.tenderedNumeric();
    return handed > total ? Math.round((handed - total) * 100) / 100 : 0;
  });

  ngOnInit(): void {
    this.loadPosData();
  }

  loadPosData(): void {
    this.catalogApi.listCategories().subscribe({ next: (c) => this.categories.set(c) });
    this.catalogApi.listProducts().subscribe({ next: (p) => this.products.set(p) });
    this.salesApi.listCustomers().subscribe({ next: (c) => this.customers.set(c) });
    this.commercialApi.listPriceLists(true).subscribe({ next: (pl) => this.priceLists.set(pl) });
    this.promotionsApi
      .listPromotions(true)
      .subscribe({ next: (pr) => this.activePromotions.set(pr) });
    this.cashApi.listAccounts().subscribe({
      next: (accs) => {
        this.cashAccounts.set(accs);
        const active = accs.filter((a) => a.is_active);
        const defId = this.settingsApi.cachedSettings()?.default_cash_account_id;
        const preferred =
          active.find((a) => a.id === defId) ??
          active.find((a) => a.account_type === 'CASH') ??
          active[0];
        if (preferred && !this.selectedCashAccountId()) {
          this.selectedCashAccountId.set(preferred.id);
        }
      },
    });
  }

  effectiveDisplayPrice(product: Product): number {
    const base = Number(product.sale_price) || 0;
    return computePriceListUnitPrice(base, this.activePriceList());
  }

  isPositivePercent(rawPercent: string): boolean {
    return (Number(rawPercent) || 0) > 0;
  }

  private resolveLinePricing(
    product: Product,
    quantity: number,
  ): { unitPrice: number; discountPercent: number; promoLabel: string | null } {
    const pl = this.activePriceList();
    const plPrice = computePriceListUnitPrice(Number(product.sale_price) || 0, pl);
    const evaluated = evaluateProductLinePromotion(
      product,
      quantity,
      this.activePromotions(),
    );

    // Si hay promoción activa, aplicamos la tarifa más conveniente entre Promo y Lista
    if (evaluated.appliedLabel) {
      const promoNetUnit =
        evaluated.unitPrice * (1 - (evaluated.discountPercent || 0) / 100);
      if (!pl || promoNetUnit <= plPrice) {
        return {
          unitPrice: evaluated.unitPrice,
          discountPercent: evaluated.discountPercent,
          promoLabel: evaluated.appliedLabel,
        };
      }
    }

    return {
      unitPrice: plPrice,
      discountPercent: 0,
      promoLabel: pl ? `Lista ${pl.name}` : null,
    };
  }

  onCustomerChanged(customerId: string): void {
    this.selectedCustomerId.set(customerId);
    if (!customerId && this.selectedCashAccountId() === 'ON_ACCOUNT') {
      const firstAcc = this.activeCashAccounts()[0];
      this.selectedCashAccountId.set(firstAcc ? firstAcc.id : '');
    }
    // Recalcular precios automáticos según la Lista de Precios del cliente elegido
    this.cart.update((items) =>
      items.map((item) => {
        if (item.manualPrice) return item;
        const pricing = this.resolveLinePricing(item.product, item.quantity);
        return {
          ...item,
          unitPrice: pricing.unitPrice,
          discountPercent: pricing.discountPercent,
          promoLabel: pricing.promoLabel,
        };
      }),
    );
  }

  onSearchEnter(event: Event): void {
    event.preventDefault();
    const q = this.searchQuery().trim().toLowerCase();
    if (!q) return;

    const exact = this.products().find(
      (p) => p.is_active && p.code.trim().toLowerCase() === q,
    );
    const target = exact ?? this.filteredProducts()[0];
    if (target) {
      this.addProductToCart(target);
      this.searchQuery.set('');
    }
  }

  addProductToCart(product: Product): void {
    this.lastCheckout.set(null);
    this.cart.update((items) => {
      const idx = items.findIndex((i) => i.product.id === product.id);
      if (idx >= 0) {
        return items.map((item, i) => {
          if (i !== idx) return item;
          const nextQty = item.quantity + 1;
          if (item.manualPrice) {
            return { ...item, quantity: nextQty };
          }
          const pricing = this.resolveLinePricing(product, nextQty);
          return {
            ...item,
            quantity: nextQty,
            unitPrice: pricing.unitPrice,
            discountPercent: pricing.discountPercent,
            promoLabel: pricing.promoLabel,
          };
        });
      }
      const pricing = this.resolveLinePricing(product, 1);
      return [
        ...items,
        {
          product,
          quantity: 1,
          unitPrice: pricing.unitPrice,
          discountPercent: pricing.discountPercent,
          manualPrice: false,
          promoLabel: pricing.promoLabel,
        },
      ];
    });
  }

  changeItemQuantity(index: number, deltaOrExact: number, isDelta = true): void {
    this.cart.update((items) => {
      const target = items[index];
      if (!target) return items;
      const nextQty = isDelta
        ? target.quantity + deltaOrExact
        : Math.trunc(Number(deltaOrExact) || 0);
      if (nextQty <= 0) {
        return items.filter((_, i) => i !== index);
      }
      return items.map((item, i) => {
        if (i !== index) return item;
        if (item.manualPrice) {
          return { ...item, quantity: nextQty };
        }
        const pricing = this.resolveLinePricing(item.product, nextQty);
        return {
          ...item,
          quantity: nextQty,
          unitPrice: pricing.unitPrice,
          discountPercent: pricing.discountPercent,
          promoLabel: pricing.promoLabel,
        };
      });
    });
  }

  updateItemPrice(index: number, rawPrice: number): void {
    const val = Math.max(0, Number(rawPrice) || 0);
    this.cart.update((items) =>
      items.map((item, i) =>
        i === index ? { ...item, unitPrice: val, manualPrice: true, promoLabel: null } : item,
      ),
    );
  }

  removeCartItem(index: number): void {
    this.cart.update((items) => items.filter((_, i) => i !== index));
  }

  clearCart(): void {
    this.cart.set([]);
    this.globalDiscountPercent.set(0);
    this.tenderedInput.set('');
    this.posNotes = '';
  }

  lineSubtotal(item: PosCartItem): number {
    return computeNetLineTotal(item.unitPrice, item.quantity, item.discountPercent);
  }

  setQuickTendered(amount: number | 'EXACT'): void {
    if (amount === 'EXACT') {
      this.tenderedInput.set(String(this.cartTotal()));
      return;
    }
    this.tenderedInput.set(String(amount));
  }

  canCheckout(): boolean {
    if (this.cart().length === 0 || this.isSubmitting()) return false;
    if (this.isOnAccountSale()) {
      return Boolean(this.selectedCustomerId());
    }
    return Boolean(this.selectedCashAccountId());
  }

  submitCheckout(): void {
    if (!this.canCheckout()) {
      this.feedback.set({
        text:
          this.activeCashAccounts().length === 0 && !this.isOnAccountSale()
            ? 'Creá primero una Caja o Cuenta activa en el módulo Cajas para cobrar en Mostrador.'
            : 'Revisá los productos del carrito y el medio de cobro.',
        isError: true,
      });
      return;
    }

    this.isSubmitting.set(true);
    this.feedback.set(null);

    const onAccount = this.isOnAccountSale();
    const cashAccId = onAccount ? null : this.selectedCashAccountId();

    this.commercialApi
      .posCheckout({
        customer_id: this.selectedCustomerId() || null,
        cash_account_id: cashAccId,
        paid_amount: onAccount ? 0 : this.cartTotal(),
        tendered_amount: onAccount ? 0 : this.tenderedNumeric(),
        global_discount_percent: Number(this.globalDiscountPercent()) || 0,
        global_discount_amount: 0,
        notes: this.posNotes.trim() || null,
        lines: this.cart().map((item) => ({
          product_id: item.product.id,
          quantity: item.quantity,
          unit_price: item.unitPrice,
          discount_percent: item.discountPercent,
        })),
      })
      .subscribe({
        next: (res) => {
          this.isSubmitting.set(false);
          this.lastCheckout.set(res);
          this.clearCart();
          this.catalogApi.listProducts().subscribe({ next: (p) => this.products.set(p) });
          this.cashApi.listAccounts().subscribe({ next: (a) => this.cashAccounts.set(a) });
          this.feedback.set({
            text: `Venta ${res.order.order_number} registrada (-Stock y ${
              res.cash_account_name ? '+Caja en ' + res.cash_account_name : 'a Cuenta Corriente'
            }).`,
            isError: false,
          });
        },
        error: (err: HttpErrorResponse) => {
          this.isSubmitting.set(false);
          this.feedback.set({
            text: err.error?.detail ?? 'No se pudo completar la venta en Mostrador.',
            isError: true,
          });
        },
      });
  }

  openLastCheckoutTicket(): void {
    const res = this.lastCheckout();
    if (!res) return;
    this.ticketInvoice.set(this.mapOrderToInvoice(res.order));
  }

  private mapOrderToInvoice(order: SaleOrder): InvoiceViewerData {
    return {
      id: order.id,
      order_number: order.order_number,
      invoice_type: order.invoice_type,
      fiscal_voucher_number: order.fiscal_voucher_number,
      cae: order.cae,
      cae_due_date: order.cae_due_date,
      arca_qr_url: order.arca_qr_url,
      counterparty_name: order.customer_name,
      counterparty_tax_id: order.customer_tax_id,
      counterparty_tax_condition: order.customer_tax_condition,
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
}
