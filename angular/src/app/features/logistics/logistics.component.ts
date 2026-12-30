import { CurrencyPipe, DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import {
  Component,
  ElementRef,
  OnInit,
  computed,
  inject,
  signal,
  viewChildren,
} from '@angular/core';
import { FormsModule } from '@angular/forms';
import { CatalogApiService } from '../../core/catalog/catalog-api.service';
import { Category, Product } from '../../core/catalog/catalog.models';
import { LogisticsApiService } from '../../core/logistics/logistics-api.service';
import {
  ApplyPhysicalInventoryResponse,
  LogisticsTab,
  PickingSheetResponse,
  RouteSheetResponse,
} from '../../core/logistics/logistics.models';
import { OrderDeliveryStatus } from '../../core/purchases/purchases.models';
import { SalesApiService } from '../../core/sales/sales-api.service';
import { Customer, SaleOrder } from '../../core/sales/sales.models';
import { SettingsApiService } from '../../core/settings/settings-api.service';
import {
  ConfirmDialogComponent,
  ConfirmDialogState,
} from '../../shared/confirm-dialog.component';
import { compareNumber, compareText, createTableSorter } from '../../shared/table-sort';

export type OrderLogisticsFilter = 'PENDING' | 'CONFIRMED' | 'DELIVERED' | 'ALL';

export type InventorySortColumn =
  | 'code'
  | 'name'
  | 'category_name'
  | 'cost_price_1'
  | 'current_stock'
  | 'counted_stock'
  | 'delta'
  | 'valuation_impact';

export interface InventoryRowView {
  product: Product;
  countedValue: number | null;
  delta: number;
  valuationImpact: number;
  hasDifference: boolean;
}

@Component({
  selector: 'app-logistics',
  imports: [FormsModule, CurrencyPipe, DatePipe, ConfirmDialogComponent],
  templateUrl: './logistics.component.html',
  styleUrl: './logistics.component.css',
})
export class LogisticsComponent implements OnInit {
  private readonly logisticsApi = inject(LogisticsApiService);
  private readonly salesApi = inject(SalesApiService);
  private readonly catalogApi = inject(CatalogApiService);
  readonly settingsApi = inject(SettingsApiService);

  readonly countInputs = viewChildren<ElementRef<HTMLInputElement>>('countInput');

  readonly activeTab = signal<LogisticsTab>('picking');
  readonly isLoading = signal(false);
  readonly isSubmitting = signal(false);
  readonly feedback = signal<{ text: string; isError: boolean } | null>(null);
  readonly pendingConfirmation = signal<ConfirmDialogState | null>(null);

  // Datos base
  readonly orders = signal<SaleOrder[]>([]);
  readonly customers = signal<Customer[]>([]);
  readonly categories = signal<Category[]>([]);
  readonly products = signal<Product[]>([]);

  // Selector de pedidos para Picking y Hoja de Ruta
  readonly selectedOrderIds = signal<string[]>([]);
  readonly showOrderSelector = signal(true);
  readonly orderSearch = signal('');
  readonly cityFilter = signal('');
  readonly statusFilter = signal<OrderLogisticsFilter>('PENDING');

  // Planillas generadas
  readonly pickingSheet = signal<PickingSheetResponse | null>(null);
  readonly pickedProductIds = signal<string[]>([]);
  readonly routeSheet = signal<RouteSheetResponse | null>(null);

  // Inventario físico masivo (stock.quant)
  readonly countedByProductId = signal<Record<string, string>>({});
  readonly inventorySearch = signal('');
  readonly inventoryCategoryId = signal('');
  readonly onlyNegativeStock = signal(false);
  readonly onlyWithDifferences = signal(false);
  inventoryNotes = 'Recuento de inventario físico';
  readonly lastInventoryResult = signal<ApplyPhysicalInventoryResponse | null>(null);

  readonly customersById = computed<Map<string, Customer>>(() => {
    const map = new Map<string, Customer>();
    for (const c of this.customers()) {
      map.set(c.id, c);
    }
    return map;
  });

  readonly availableCities = computed<string[]>(() => {
    const set = new Set<string>();
    for (const c of this.customers()) {
      const city = c.city?.trim();
      if (city) {
        set.add(city);
      }
    }
    return Array.from(set).sort((a, b) => compareText(a, b));
  });

  readonly filteredOrders = computed<SaleOrder[]>(() => {
    const q = this.orderSearch().trim().toLowerCase();
    const city = this.cityFilter();
    const st = this.statusFilter();
    const custMap = this.customersById();

    return this.orders().filter((o) => {
      if (o.delivery_status === 'CANCELLED') {
        return false;
      }
      if (st === 'PENDING' && o.delivery_status === 'DELIVERED') {
        return false;
      }
      if (st === 'CONFIRMED' && o.delivery_status !== 'CONFIRMED') {
        return false;
      }
      if (st === 'DELIVERED' && o.delivery_status !== 'DELIVERED') {
        return false;
      }
      const cust = custMap.get(o.customer_id);
      const custCity = cust?.city?.trim() ?? '';
      if (city && custCity !== city) {
        return false;
      }
      if (q) {
        const haystack = [
          o.order_number,
          o.customer_name,
          custCity,
          cust?.address ?? '',
          o.notes ?? '',
        ]
          .join(' ')
          .toLowerCase();
        if (!haystack.includes(q)) {
          return false;
        }
      }
      return true;
    });
  });

  readonly allFilteredOrdersSelected = computed<boolean>(() => {
    const visible = this.filteredOrders();
    if (visible.length === 0) {
      return false;
    }
    const sel = new Set(this.selectedOrderIds());
    return visible.every((o) => sel.has(o.id));
  });

  readonly pickedCount = computed<number>(() => {
    const sheet = this.pickingSheet();
    if (!sheet) {
      return 0;
    }
    const picked = new Set(this.pickedProductIds());
    return sheet.items.filter((i) => picked.has(i.product_id)).length;
  });

  readonly inventorySorter = createTableSorter<InventoryRowView, InventorySortColumn>(
    {
      code: (a, b, f) => compareText(a.product.code, b.product.code) * f,
      name: (a, b, f) => compareText(a.product.name, b.product.name) * f,
      category_name: (a, b, f) =>
        compareText(a.product.category_name, b.product.category_name) * f,
      cost_price_1: (a, b, f) =>
        compareNumber(a.product.cost_price_1, b.product.cost_price_1) * f,
      current_stock: (a, b, f) =>
        compareNumber(a.product.current_stock, b.product.current_stock) * f,
      counted_stock: (a, b, f) => compareNumber(a.countedValue, b.countedValue) * f,
      delta: (a, b, f) => compareNumber(a.delta, b.delta) * f,
      valuation_impact: (a, b, f) => compareNumber(a.valuationImpact, b.valuationImpact) * f,
    },
    (a, b) => compareText(a.product.code, b.product.code),
  );

  readonly allInventoryRows = computed<InventoryRowView[]>(() => {
    const map = this.countedByProductId();
    return this.products().map((product) => {
      const raw = map[product.id];
      const trimmed = raw !== undefined ? String(raw).trim() : '';
      const parsed = trimmed !== '' ? Number.parseInt(trimmed, 10) : Number.NaN;
      const hasValidCount = Number.isInteger(parsed);
      const countedValue = hasValidCount ? parsed : null;
      const delta = countedValue !== null ? countedValue - product.current_stock : 0;
      const hasDifference = countedValue !== null && delta !== 0;
      const cost = Number(product.cost_price_1) || 0;
      const valuationImpact = hasDifference ? Math.round(delta * cost * 100) / 100 : 0;
      return {
        product,
        countedValue,
        delta,
        valuationImpact,
        hasDifference,
      };
    });
  });

  readonly filteredInventoryRows = computed<InventoryRowView[]>(() => {
    const q = this.inventorySearch().trim().toLowerCase();
    const catId = this.inventoryCategoryId();
    const negOnly = this.onlyNegativeStock();
    const diffOnly = this.onlyWithDifferences();

    const filtered = this.allInventoryRows().filter((row) => {
      if (catId && row.product.category_id !== catId) {
        return false;
      }
      if (negOnly && row.product.current_stock >= 0) {
        return false;
      }
      if (diffOnly && !row.hasDifference) {
        return false;
      }
      if (q) {
        const hay = `${row.product.code} ${row.product.name} ${row.product.category_name}`.toLowerCase();
        if (!hay.includes(q)) {
          return false;
        }
      }
      return true;
    });

    return this.inventorySorter.sort(filtered);
  });

  readonly pendingInventoryDifferences = computed<InventoryRowView[]>(() =>
    this.allInventoryRows().filter((r) => r.hasDifference),
  );

  readonly netInventoryUnitsDelta = computed<number>(() =>
    this.pendingInventoryDifferences().reduce((acc, r) => acc + r.delta, 0),
  );

  readonly netInventoryValuationImpact = computed<number>(() =>
    this.pendingInventoryDifferences().reduce((acc, r) => acc + r.valuationImpact, 0),
  );

  readonly negativeStockProductsCount = computed<number>(() =>
    this.products().filter((p) => p.current_stock < 0).length,
  );

  ngOnInit(): void {
    const launch = this.logisticsApi.consumePendingLaunch();
    if (launch) {
      this.activeTab.set(launch.tab);
      if (launch.orderIds && launch.orderIds.length > 0) {
        this.selectedOrderIds.set(launch.orderIds);
        this.statusFilter.set('ALL');
      }
    }

    this.loadWorkspaceData(launch?.orderIds && launch.orderIds.length > 0 ? launch.tab : null);
  }

  selectTab(tab: LogisticsTab): void {
    this.activeTab.set(tab);
    this.feedback.set(null);
  }

  loadWorkspaceData(autoGenerateForTab: LogisticsTab | null = null): void {
    this.isLoading.set(true);
    this.salesApi.listCustomers().subscribe({
      next: (custs) => this.customers.set(custs),
    });
    this.salesApi.listOrders({ excludeCancelled: true }).subscribe({
      next: (ords) => {
        this.orders.set(ords);
        this.isLoading.set(false);
        if (autoGenerateForTab === 'picking' && this.selectedOrderIds().length > 0) {
          this.generatePickingSheet();
        } else if (autoGenerateForTab === 'route' && this.selectedOrderIds().length > 0) {
          this.generateRouteSheet();
        }
      },
      error: () => this.isLoading.set(false),
    });
    this.catalogApi.listCategories().subscribe({
      next: (cats) => this.categories.set(cats),
    });
    this.reloadCatalogProducts();
  }

  reloadCatalogProducts(): void {
    this.catalogApi.listProducts().subscribe({
      next: (prods) => this.products.set(prods),
    });
  }

  customerCityOf(order: SaleOrder): string {
    return this.customersById().get(order.customer_id)?.city?.trim() || '—';
  }

  deliveryStatusLabel(status: OrderDeliveryStatus): string {
    if (status === 'DELIVERED') return 'Entregado';
    if (status === 'CONFIRMED') return 'Confirmado';
    if (status === 'CANCELLED') return 'Cancelado';
    return 'Por confirmar';
  }

  isOrderSelected(orderId: string): boolean {
    return this.selectedOrderIds().includes(orderId);
  }

  toggleOrderSelection(orderId: string): void {
    this.selectedOrderIds.update((curr) =>
      curr.includes(orderId) ? curr.filter((id) => id !== orderId) : [...curr, orderId],
    );
  }

  toggleSelectAllVisibleOrders(): void {
    const visibleIds = this.filteredOrders().map((o) => o.id);
    if (this.allFilteredOrdersSelected()) {
      const visibleSet = new Set(visibleIds);
      this.selectedOrderIds.update((curr) => curr.filter((id) => !visibleSet.has(id)));
    } else {
      this.selectedOrderIds.update((curr) => Array.from(new Set([...curr, ...visibleIds])));
    }
  }

  clearOrderSelection(): void {
    this.selectedOrderIds.set([]);
  }

  generatePickingSheet(): void {
    const ids = this.selectedOrderIds();
    if (ids.length === 0) {
      this.feedback.set({
        text: 'Seleccioná al menos un pedido de venta para armar el Picking consolidado.',
        isError: true,
      });
      return;
    }
    this.isSubmitting.set(true);
    this.feedback.set(null);
    this.logisticsApi.buildPickingSheet(ids).subscribe({
      next: (sheet) => {
        this.pickingSheet.set(sheet);
        this.pickedProductIds.set([]);
        this.showOrderSelector.set(false);
        this.isSubmitting.set(false);
      },
      error: (err: HttpErrorResponse) => {
        this.isSubmitting.set(false);
        this.feedback.set({
          text: err.error?.detail ?? 'No se pudo generar la planilla de Picking.',
          isError: true,
        });
      },
    });
  }

  generateRouteSheet(): void {
    const ids = this.selectedOrderIds();
    if (ids.length === 0) {
      this.feedback.set({
        text: 'Seleccioná al menos un pedido de venta para armar la Hoja de Ruta.',
        isError: true,
      });
      return;
    }
    this.isSubmitting.set(true);
    this.feedback.set(null);
    this.logisticsApi.buildRouteSheet(ids).subscribe({
      next: (sheet) => {
        this.routeSheet.set(sheet);
        this.showOrderSelector.set(false);
        this.isSubmitting.set(false);
      },
      error: (err: HttpErrorResponse) => {
        this.isSubmitting.set(false);
        this.feedback.set({
          text: err.error?.detail ?? 'No se pudo generar la Hoja de Ruta.',
          isError: true,
        });
      },
    });
  }

  switchToRouteWithSameOrders(): void {
    this.activeTab.set('route');
    this.generateRouteSheet();
  }

  switchToPickingWithSameOrders(): void {
    this.activeTab.set('picking');
    this.generatePickingSheet();
  }

  isProductPicked(productId: string): boolean {
    return this.pickedProductIds().includes(productId);
  }

  togglePickedProduct(productId: string): void {
    this.pickedProductIds.update((curr) =>
      curr.includes(productId)
        ? curr.filter((id) => id !== productId)
        : [...curr, productId],
    );
  }

  markAllPicked(): void {
    const sheet = this.pickingSheet();
    if (!sheet) return;
    this.pickedProductIds.set(sheet.items.map((i) => i.product_id));
  }

  resetPickedChecklist(): void {
    this.pickedProductIds.set([]);
  }

  printCurrentDocument(): void {
    window.print();
  }

  requestDeliverAllRouteOrders(): void {
    const route = this.routeSheet();
    if (!route || route.undelivered_order_ids.length === 0) {
      return;
    }
    const count = route.undelivered_order_ids.length;
    this.pendingConfirmation.set({
      title: 'Marcar Ruta como Entregada (-Stock)',
      message: `¿Confirmás marcar ${count} pedido(s) pendiente(s) de esta Hoja de Ruta como ENTREGADOS y descontar su stock del depósito?`,
      confirmLabel: 'Sí, entregar ruta',
      cancelLabel: 'Cancelar',
      onConfirm: () => this.executeDeliverRouteOrders(route.undelivered_order_ids),
    });
  }

  private executeDeliverRouteOrders(orderIds: string[]): void {
    this.isSubmitting.set(true);
    this.salesApi.batchDeliverOrders(orderIds).subscribe({
      next: (res) => {
        this.pendingConfirmation.set(null);
        this.feedback.set({
          text: `Se marcaron ${res.processed_count} pedido(s) de la ruta como ENTREGADOS y se descontó el stock.`,
          isError: false,
        });
        this.reloadCatalogProducts();
        this.salesApi.listOrders({ excludeCancelled: true }).subscribe({
          next: (ords) => this.orders.set(ords),
        });
        this.generateRouteSheet();
      },
      error: (err: HttpErrorResponse) => {
        this.isSubmitting.set(false);
        this.pendingConfirmation.set(null);
        this.feedback.set({
          text: err.error?.detail ?? 'No se pudieron entregar los pedidos de la ruta.',
          isError: true,
        });
      },
    });
  }

  // Inventario físico masivo
  countedInputOf(productId: string): string {
    return this.countedByProductId()[productId] ?? '';
  }

  onCountedInputChange(productId: string, rawValue: string | number | null): void {
    const strVal = rawValue === null || rawValue === undefined ? '' : String(rawValue);
    this.countedByProductId.update((prev) => {
      const next = { ...prev };
      if (strVal.trim() === '') {
        delete next[productId];
      } else {
        next[productId] = strVal;
      }
      return next;
    });
  }

  setCountedZero(productId: string): void {
    this.onCountedInputChange(productId, '0');
  }

  copySystemStockToCounted(product: Product): void {
    this.onCountedInputChange(product.id, String(product.current_stock));
  }

  clearAllInventoryCounts(): void {
    this.countedByProductId.set({});
    this.onlyWithDifferences.set(false);
  }

  onCountInputEnter(event: Event, rowIndex: number): void {
    event.preventDefault();
    const inputs = this.countInputs();
    const next = inputs[rowIndex + 1]?.nativeElement;
    if (next) {
      next.focus();
      next.select();
    }
  }

  requestApplyPhysicalInventory(): void {
    const diffs = this.pendingInventoryDifferences();
    if (diffs.length === 0) {
      this.feedback.set({
        text: 'Ingresá al menos un Stock Contado distinto al Stock en Sistema para aplicar el recuento.',
        isError: true,
      });
      return;
    }
    this.pendingConfirmation.set({
      title: 'Aplicar Recuento de Inventario Físico',
      message: `Se ajustará el stock de ${diffs.length} producto(s) con diferencia y se registrará cada movimiento en el Kardex. ¿Confirmás aplicar el recuento?`,
      confirmLabel: 'Sí, aplicar ajustes',
      cancelLabel: 'Revisar',
      onConfirm: () => this.executeApplyPhysicalInventory(),
    });
  }

  private executeApplyPhysicalInventory(): void {
    const diffs = this.pendingInventoryDifferences();
    if (diffs.length === 0) {
      this.dismissConfirmation();
      return;
    }
    this.isSubmitting.set(true);
    this.logisticsApi
      .applyPhysicalInventory({
        notes: this.inventoryNotes.trim() || 'Recuento de inventario físico',
        items: diffs.map((r) => ({
          product_id: r.product.id,
          counted_stock: r.countedValue ?? r.product.current_stock,
        })),
      })
      .subscribe({
        next: (res) => {
          this.isSubmitting.set(false);
          this.pendingConfirmation.set(null);
          this.lastInventoryResult.set(res);
          this.countedByProductId.set({});
          this.onlyWithDifferences.set(false);
          this.reloadCatalogProducts();
          this.feedback.set({
            text: `Recuento aplicado con éxito: ${res.adjusted_count} producto(s) regularizado(s) en stock y Kardex.`,
            isError: false,
          });
        },
        error: (err: HttpErrorResponse) => {
          this.isSubmitting.set(false);
          this.pendingConfirmation.set(null);
          this.feedback.set({
            text: err.error?.detail ?? 'Error al aplicar el inventario físico masivo.',
            isError: true,
          });
        },
      });
  }

  executeConfirmedAction(): void {
    this.pendingConfirmation()?.onConfirm();
  }

  dismissConfirmation(): void {
    if (this.isSubmitting()) return;
    this.pendingConfirmation.set(null);
  }
}
