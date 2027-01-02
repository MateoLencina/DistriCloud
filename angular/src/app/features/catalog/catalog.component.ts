import { CurrencyPipe, DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, HostListener, OnInit, computed, inject, signal } from '@angular/core';
import { FormBuilder, FormsModule, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router } from '@angular/router';
import { CatalogApiService } from '../../core/catalog/catalog-api.service';
import { CommercialApiService } from '../../core/commercial/commercial-api.service';
import { PriceList } from '../../core/commercial/commercial.models';
import { LogisticsApiService } from '../../core/logistics/logistics-api.service';
import {
  Category,
  MassPriceUpdateResponse,
  MassPriceUpdateTarget,
  Product,
  ProductExportField,
  StockMovement,
  calculateMarginOnSale,
  calculateSuggestedSalePrice,
} from '../../core/catalog/catalog.models';
import { SettingsApiService } from '../../core/settings/settings-api.service';
import { applyPriceRounding } from '../../core/settings/settings.models';
import {
  ConfirmDialogComponent,
  ConfirmDialogState,
} from '../../shared/confirm-dialog.component';
import { compareNumber, compareText, createTableSorter } from '../../shared/table-sort';

export type ProductSortColumn =
  | 'code'
  | 'name'
  | 'category_name'
  | 'current_stock'
  | 'cost_price_1'
  | 'cost_price_2'
  | 'margin_percent'
  | 'sale_price';

export type SortDirection = 'asc' | 'desc';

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
  selector: 'app-catalog',
  imports: [ReactiveFormsModule, FormsModule, CurrencyPipe, DatePipe, ConfirmDialogComponent],
  templateUrl: './catalog.component.html',
  styleUrl: './catalog.component.css',
})
export class CatalogComponent implements OnInit {
  private readonly catalogApi = inject(CatalogApiService);
  private readonly commercialApi = inject(CommercialApiService);
  private readonly settingsApi = inject(SettingsApiService);
  private readonly logisticsApi = inject(LogisticsApiService);
  private readonly router = inject(Router, { optional: true });
  private readonly fb = inject(FormBuilder);

  readonly categories = signal<Category[]>([]);
  readonly products = signal<Product[]>([]);
  readonly isLoading = signal(false);
  readonly feedback = signal<{ text: string; isError: boolean } | null>(null);

  searchTerm = '';
  selectedCategoryFilter = '';

  // Ordenamiento interactivo por columna (estilo Odoo)
  readonly sortColumn = signal<ProductSortColumn | null>(null);
  readonly sortDirection = signal<SortDirection>('asc');

  readonly sortedProducts = computed<Product[]>(() => {
    const items = this.products();
    const col = this.sortColumn();
    if (!col) {
      return items;
    }
    const factor = this.sortDirection() === 'asc' ? 1 : -1;

    return [...items].sort((a, b) => {
      if (col === 'cost_price_2') {
        const aMissing = a.cost_price_2 === null;
        const bMissing = b.cost_price_2 === null;
        if (aMissing && bMissing) {
          return a.name.localeCompare(b.name, 'es', { sensitivity: 'base' });
        }
        if (aMissing) return 1;
        if (bMissing) return -1;
        const diff = Number(a.cost_price_2) - Number(b.cost_price_2);
        return diff !== 0
          ? diff * factor
          : a.name.localeCompare(b.name, 'es', { sensitivity: 'base' });
      }

      let cmp = 0;
      switch (col) {
        case 'code':
          cmp = a.code.localeCompare(b.code, 'es', { numeric: true, sensitivity: 'base' });
          break;
        case 'name':
          cmp = a.name.localeCompare(b.name, 'es', { sensitivity: 'base' });
          break;
        case 'category_name':
          cmp = a.category_name.localeCompare(b.category_name, 'es', { sensitivity: 'base' });
          break;
        case 'current_stock':
          cmp = a.current_stock - b.current_stock;
          break;
        case 'cost_price_1':
          cmp = Number(a.cost_price_1) - Number(b.cost_price_1);
          break;
        case 'margin_percent':
          cmp = Number(a.margin_percent) - Number(b.margin_percent);
          break;
        case 'sale_price':
          cmp = Number(a.sale_price) - Number(b.sale_price);
          break;
      }

      if (cmp !== 0) {
        return cmp * factor;
      }
      return a.name.localeCompare(b.name, 'es', { sensitivity: 'base' });
    });
  });

  // Selección masiva para eliminación de productos
  readonly selectedIds = signal<string[]>([]);
  readonly isDeleting = signal(false);
  readonly pendingConfirmation = signal<ConfirmDialogState | null>(null);

  // Panel de importación desde Odoo (.xlsx / .csv)
  readonly showImportPanel = signal(false);
  readonly isImporting = signal(false);
  selectedImportFile: File | null = null;
  updateExistingOnImport = true;

  // Panel de Ajuste Masivo de Precios % (#60)
  readonly showMassPricePanel = signal(false);
  readonly isUpdatingMassPrices = signal(false);
  massPriceTarget: MassPriceUpdateTarget = 'SALE_PRICE';
  massPriceScope: 'ALL' | 'CATEGORY' | 'SELECTED' = 'ALL';
  massPriceCategoryId = '';
  massPricePercent = 10;
  massPriceRoundCommercial = true;
  readonly massPricePreview = signal<MassPriceUpdateResponse | null>(null);

  // Panel de Listas de Precios (#60)
  readonly showPriceListsPanel = signal(false);
  readonly priceLists = signal<PriceList[]>([]);
  readonly editingPriceListId = signal<string | null>(null);
  readonly isSavingPriceList = signal(false);
  priceListName = '';
  priceListPercent = -10;
  priceListRoundCommercial = true;
  priceListNotes = '';

  readonly showCategoryForm = signal(false);
  newCategoryName = '';
  newCategoryParentId = '';

  // Panel de exportación eligiendo campos (#62)
  readonly showExportPanel = signal(false);
  readonly exportFieldOptions: { key: ProductExportField; label: string }[] = [
    { key: 'code', label: 'Código / ID' },
    { key: 'name', label: 'Nombre del producto' },
    { key: 'full_category', label: 'Categoría completa (Padre / Subcat.)' },
    { key: 'category', label: 'Categoría principal' },
    { key: 'subcategory', label: 'Subcategoría' },
    { key: 'current_stock', label: 'Cantidad / Stock disponible' },
    { key: 'cost_price_1', label: 'Costo 1' },
    { key: 'cost_price_2', label: 'Costo 2 (Comparativo)' },
    { key: 'margin_percent', label: 'Margen % (s/Venta)' },
    { key: 'sale_price', label: 'Precio de Venta' },
    { key: 'vat_rate', label: 'IVA %' },
  ];
  readonly selectedExportFields = signal<ProductExportField[]>([
    'code',
    'name',
    'full_category',
    'current_stock',
    'cost_price_1',
    'cost_price_2',
    'margin_percent',
    'sale_price',
    'vat_rate',
  ]);

  readonly showProductForm = signal(false);
  readonly editingProductId = signal<string | null>(null);
  readonly isSavingProduct = signal(false);
  readonly suggestedPrice = signal<number>(0);

  readonly productForm = this.fb.group({
    code: ['', [Validators.maxLength(40)]],
    name: ['', [Validators.required, Validators.minLength(2), Validators.maxLength(140)]],
    category_id: [''],
    initial_stock: [0 as number | null],
    cost_price_1: [0 as number | null, [Validators.min(0)]],
    cost_price_2: [null as number | null, [Validators.min(0)]],
    margin_percent: [30 as number | null, [Validators.min(0)]],
    sale_price: [0 as number | null, [Validators.min(0)]],
    vat_rate: [21 as number],
  });

  readonly selectedStockProduct = signal<Product | null>(null);
  readonly stockMovements = signal<StockMovement[]>([]);
  readonly isAdjustingStock = signal(false);

  readonly movementSorter = createTableSorter<
    StockMovement,
    'occurred_at' | 'movement_type' | 'quantity_delta' | 'resulting_stock' | 'notes'
  >({
    occurred_at: (a, b, f) => compareText(a.occurred_at, b.occurred_at) * f,
    movement_type: (a, b, f) => compareText(a.movement_type, b.movement_type) * f,
    quantity_delta: (a, b, f) => compareNumber(a.quantity_delta, b.quantity_delta) * f,
    resulting_stock: (a, b, f) => compareNumber(a.resulting_stock, b.resulting_stock) * f,
    notes: (a, b, f) => compareText(a.notes, b.notes) * f,
  });

  readonly sortedStockMovements = computed(() => this.movementSorter.sort(this.stockMovements()));

  readonly stockForm = this.fb.nonNullable.group({
    quantity_delta: [1, [Validators.required]],
    notes: [''],
  });

  readonly allVisibleSelected = computed(
    () =>
      this.products().length > 0 &&
      this.products().every((p) => this.selectedIds().includes(p.id)),
  );

  ngOnInit(): void {
    this.loadInitialData();
  }

  openPhysicalInventory(): void {
    this.logisticsApi.prepareLaunch('inventory');
    void this.router?.navigate(['/logistica']);
  }

  toggleMassPricePanel(): void {
    const next = !this.showMassPricePanel();
    this.showMassPricePanel.set(next);
    if (next) {
      this.massPricePreview.set(null);
      if (this.selectedIds().length > 0) {
        this.massPriceScope = 'SELECTED';
      }
    }
  }

  runMassPriceUpdate(dryRun: boolean): void {
    const pct = Number(this.massPricePercent);
    if (!Number.isFinite(pct) || pct === 0) {
      this.setFeedback('Ingresá un porcentaje distinto de 0% (ej. 10 o -5).', true);
      return;
    }
    if (this.massPriceScope === 'CATEGORY' && !this.massPriceCategoryId) {
      this.setFeedback('Seleccioná la categoría a actualizar.', true);
      return;
    }
    if (this.massPriceScope === 'SELECTED' && this.selectedIds().length === 0) {
      this.setFeedback('Seleccioná al menos un producto en la tabla.', true);
      return;
    }

    this.isUpdatingMassPrices.set(true);
    this.catalogApi
      .massUpdatePrices({
        target: this.massPriceTarget,
        percentage: pct,
        category_id: this.massPriceScope === 'CATEGORY' ? this.massPriceCategoryId : null,
        product_ids: this.massPriceScope === 'SELECTED' ? this.selectedIds() : null,
        round_commercial: this.massPriceRoundCommercial,
        dry_run: dryRun,
      })
      .subscribe({
        next: (res) => {
          this.isUpdatingMassPrices.set(false);
          if (dryRun) {
            this.massPricePreview.set(res);
          } else {
            this.massPricePreview.set(null);
            this.showMassPricePanel.set(false);
            this.loadProducts();
            this.setFeedback(
              `Precios actualizados en lote: ${res.updated_count} producto(s) modificado(s).`,
              false,
            );
          }
        },
        error: (err: unknown) => {
          this.isUpdatingMassPrices.set(false);
          this.handleHttpError(err, 'No se pudo procesar la actualización masiva de precios.');
        },
      });
  }

  togglePriceListsPanel(): void {
    const next = !this.showPriceListsPanel();
    this.showPriceListsPanel.set(next);
    if (next) {
      this.loadPriceLists();
    }
  }

  loadPriceLists(): void {
    this.commercialApi.listPriceLists(false).subscribe({
      next: (lists) => this.priceLists.set(lists),
    });
  }

  resetPriceListForm(): void {
    this.editingPriceListId.set(null);
    this.priceListName = '';
    this.priceListPercent = -10;
    this.priceListRoundCommercial = true;
    this.priceListNotes = '';
  }

  startEditPriceList(pl: PriceList): void {
    this.editingPriceListId.set(pl.id);
    this.priceListName = pl.name;
    this.priceListPercent = Number(pl.adjustment_percent);
    this.priceListRoundCommercial = pl.round_commercial;
    this.priceListNotes = pl.notes ?? '';
  }

  savePriceList(): void {
    const cleanName = this.priceListName.trim();
    if (cleanName.length < 2 || this.isSavingPriceList()) {
      return;
    }
    this.isSavingPriceList.set(true);
    const payload = {
      name: cleanName,
      adjustment_percent: Number(this.priceListPercent) || 0,
      round_commercial: this.priceListRoundCommercial,
      is_active: true,
      notes: this.priceListNotes.trim() || null,
    };
    const editId = this.editingPriceListId();
    const req$ = editId
      ? this.commercialApi.updatePriceList(editId, payload)
      : this.commercialApi.createPriceList(payload);

    req$.subscribe({
      next: () => {
        this.isSavingPriceList.set(false);
        this.resetPriceListForm();
        this.loadPriceLists();
        this.setFeedback(
          editId ? 'Lista de precios actualizada.' : 'Lista de precios creada.',
          false,
        );
      },
      error: (err: unknown) => {
        this.isSavingPriceList.set(false);
        this.handleHttpError(err, 'No se pudo guardar la lista de precios.');
      },
    });
  }

  requestDeletePriceList(pl: PriceList): void {
    this.pendingConfirmation.set({
      title: 'Eliminar Lista de Precios',
      message: `¿Confirmás eliminar la lista '${pl.name}'? Los clientes que la tenían asignada pasarán al precio base del catálogo.`,
      confirmLabel: 'Sí, eliminar',
      cancelLabel: 'Cancelar',
      onConfirm: () => {
        this.commercialApi.deletePriceList(pl.id).subscribe({
          next: () => {
            this.pendingConfirmation.set(null);
            this.loadPriceLists();
            this.setFeedback(`Lista '${pl.name}' eliminada.`, false);
          },
          error: (err: unknown) => {
            this.pendingConfirmation.set(null);
            this.handleHttpError(err, 'No se pudo eliminar la lista de precios.');
          },
        });
      },
    });
  }

  loadInitialData(): void {
    this.catalogApi.listCategories().subscribe({
      next: (cats) => this.categories.set(cats),
    });
    this.loadProducts();
  }

  loadProducts(): void {
    this.isLoading.set(true);
    this.catalogApi
      .listProducts({
        categoryId: this.selectedCategoryFilter || undefined,
        search: this.searchTerm || undefined,
      })
      .subscribe({
        next: (items) => {
          this.products.set(items);
          const visible = new Set(items.map((p) => p.id));
          this.selectedIds.update((prev) => prev.filter((id) => visible.has(id)));
          this.isLoading.set(false);
        },
        error: () => {
          this.isLoading.set(false);
          this.setFeedback('No se pudo cargar el catálogo de productos.', true);
        },
      });
  }

  isSelected(productId: string): boolean {
    return this.selectedIds().includes(productId);
  }

  toggleSelection(productId: string): void {
    this.selectedIds.update((prev) =>
      prev.includes(productId) ? prev.filter((id) => id !== productId) : [...prev, productId],
    );
  }

  toggleSelectAll(): void {
    if (this.allVisibleSelected()) {
      this.selectedIds.set([]);
    } else {
      this.selectedIds.set(this.products().map((p) => p.id));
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

  requestDeleteProduct(product: Product): void {
    this.pendingConfirmation.set({
      title: 'Eliminar producto',
      message: `¿Estás seguro de que querés eliminar este producto (${product.code} - ${product.name})?`,
      confirmLabel: 'Sí, eliminar',
      cancelLabel: 'No',
      onConfirm: () => this.onDeleteProduct(product),
    });
  }

  requestBatchDeleteSelected(): void {
    const count = this.selectedIds().length;
    if (count === 0) {
      return;
    }
    this.pendingConfirmation.set({
      title: 'Eliminar productos seleccionados',
      message: `¿Estás seguro de que querés eliminar los ${count} producto(s) seleccionados?`,
      confirmLabel: 'Sí, eliminar',
      cancelLabel: 'No',
      onConfirm: () => this.onBatchDeleteSelected(),
    });
  }

  requestDeleteCategory(category: Category): void {
    this.pendingConfirmation.set({
      title: 'Eliminar categoría',
      message: `¿Estás seguro de que querés eliminar la categoría "${category.name}"? Los productos asociados quedarán como "Sin categoría".`,
      confirmLabel: 'Sí, eliminar',
      cancelLabel: 'No',
      onConfirm: () => this.onDeleteCategory(category),
    });
  }

  onDeleteCategory(category: Category): void {
    this.catalogApi.deleteCategory(category.id).subscribe({
      next: () => {
        this.categories.update((prev) => prev.filter((c) => c.id !== category.id));
        if (this.selectedCategoryFilter === category.id) {
          this.selectedCategoryFilter = '';
        }
        if (this.productForm.controls.category_id.value === category.id) {
          this.productForm.controls.category_id.setValue('');
        }
        this.loadProducts();
        this.setFeedback(`Categoría '${category.name}' eliminada.`, false);
      },
      error: (err: unknown) => this.handleHttpError(err, 'No se pudo eliminar la categoría.'),
    });
  }

  toggleSort(column: ProductSortColumn): void {
    if (this.sortColumn() === column) {
      this.sortDirection.update((dir) => (dir === 'asc' ? 'desc' : 'asc'));
    } else {
      this.sortColumn.set(column);
      this.sortDirection.set('asc');
    }
  }

  sortIcon(column: ProductSortColumn): string {
    if (this.sortColumn() !== column) {
      return '⇅';
    }
    return this.sortDirection() === 'asc' ? '▲' : '▼';
  }

  ariaSortFor(column: ProductSortColumn): 'ascending' | 'descending' | 'none' {
    if (this.sortColumn() !== column) {
      return 'none';
    }
    return this.sortDirection() === 'asc' ? 'ascending' : 'descending';
  }

  onDeleteProduct(product: Product): void {
    if (this.isDeleting()) {
      return;
    }
    this.isDeleting.set(true);
    this.catalogApi.deleteProduct(product.id).subscribe({
      next: () => {
        this.isDeleting.set(false);
        this.products.update((prev) => prev.filter((p) => p.id !== product.id));
        this.selectedIds.update((prev) => prev.filter((id) => id !== product.id));
        if (this.selectedStockProduct()?.id === product.id) {
          this.closeKardexPanel();
        }
        this.setFeedback(`Producto '${product.code} - ${product.name}' eliminado.`, false);
      },
      error: (err: unknown) => {
        this.isDeleting.set(false);
        this.handleHttpError(err, 'No se pudo eliminar el producto.');
      },
    });
  }

  onBatchDeleteSelected(): void {
    const ids = this.selectedIds();
    if (ids.length === 0 || this.isDeleting()) {
      return;
    }
    this.isDeleting.set(true);
    this.catalogApi.batchDeleteProducts(ids).subscribe({
      next: (res) => {
        this.isDeleting.set(false);
        this.clearSelection();
        this.loadProducts();
        if (res.skipped_in_use.length > 0) {
          this.setFeedback(
            `Se eliminaron ${res.deleted_count} producto(s). No se pudieron borrar por figurar en pedidos activos: ${res.skipped_in_use.join(', ')}.`,
            false,
          );
        } else {
          this.setFeedback(`${res.deleted_count} producto(s) eliminados de la base de datos.`, false);
        }
      },
      error: (err: unknown) => {
        this.isDeleting.set(false);
        this.handleHttpError(err, 'No se pudieron eliminar los productos seleccionados.');
      },
    });
  }

  onImportFileSelected(event: Event): void {
    const inputEl = event.target as HTMLInputElement;
    this.selectedImportFile = inputEl.files && inputEl.files.length > 0 ? inputEl.files[0] : null;
  }

  async onSubmitImport(): Promise<void> {
    if (!this.selectedImportFile || this.isImporting()) {
      return;
    }
    this.isImporting.set(true);
    try {
      const buffer = await this.selectedImportFile.arrayBuffer();
      const base64 = arrayBufferToBase64(buffer);
      this.importFromBase64(this.selectedImportFile.name, base64);
    } catch {
      this.isImporting.set(false);
      this.setFeedback('No se pudo leer el archivo seleccionado.', true);
    }
  }

  importFromBase64(filename: string, contentBase64: string): void {
    this.isImporting.set(true);
    this.catalogApi
      .importProducts({
        filename,
        content_base64: contentBase64,
        update_existing: this.updateExistingOnImport,
      })
      .subscribe({
        next: (res) => {
          this.isImporting.set(false);
          this.selectedImportFile = null;
          this.showImportPanel.set(false);
          this.loadInitialData();
          this.setFeedback(
            `Importación completada: ${res.created_count} nuevos, ${res.updated_count} actualizados y ${res.categories_created_count} categorías creadas.`,
            false,
          );
        },
        error: (err: unknown) => {
          this.isImporting.set(false);
          this.handleHttpError(err, 'No se pudo importar el archivo de productos.');
        },
      });
  }

  onExportCatalog(format: 'xlsx' | 'csv'): void {
    const fields = this.selectedExportFields();
    if (fields.length === 0) {
      this.setFeedback('Seleccioná al menos un campo para exportar.', true);
      return;
    }
    this.catalogApi
      .exportProducts(format, {
        categoryId: this.selectedCategoryFilter || undefined,
        search: this.searchTerm || undefined,
        fields,
      })
      .subscribe({
        next: (blob) => {
          const url = URL.createObjectURL(blob);
          const link = document.createElement('a');
          link.href = url;
          link.download = `productos_districloud.${format}`;
          link.click();
          URL.revokeObjectURL(url);
        },
        error: (err: unknown) => this.handleHttpError(err, 'No se pudo exportar el catálogo.'),
      });
  }

  isExportFieldSelected(field: ProductExportField): boolean {
    return this.selectedExportFields().includes(field);
  }

  toggleExportField(field: ProductExportField): void {
    this.selectedExportFields.update((curr) => {
      if (curr.includes(field)) {
        return curr.filter((f) => f !== field);
      }
      const ordered = this.exportFieldOptions.map((o) => o.key);
      const nextSet = new Set<ProductExportField>([...curr, field]);
      return ordered.filter((k) => nextSet.has(k));
    });
  }

  applyExportFieldsPreset(preset: 'ALL' | 'CUSTOMER_LIST' | 'STOCK_ONLY'): void {
    if (preset === 'CUSTOMER_LIST') {
      this.selectedExportFields.set(['code', 'name', 'full_category', 'sale_price']);
      return;
    }
    if (preset === 'STOCK_ONLY') {
      this.selectedExportFields.set(['code', 'name', 'full_category', 'current_stock']);
      return;
    }
    this.selectedExportFields.set([
      'code',
      'name',
      'full_category',
      'current_stock',
      'cost_price_1',
      'cost_price_2',
      'margin_percent',
      'sale_price',
      'vat_rate',
    ]);
  }

  categoryLabel(cat: Category): string {
    return cat.full_name || cat.name;
  }

  onCreateCategory(): void {
    const clean = this.newCategoryName.trim();
    if (clean.length < 2) {
      return;
    }
    this.catalogApi
      .createCategory({
        name: clean,
        parent_id: this.newCategoryParentId || null,
      })
      .subscribe({
        next: (created) => {
          this.catalogApi.listCategories().subscribe({
            next: (cats) => this.categories.set(cats),
          });
          this.productForm.controls.category_id.setValue(created.id);
          this.newCategoryName = '';
          this.newCategoryParentId = '';
          this.showCategoryForm.set(false);
          this.setFeedback(`Categoría '${this.categoryLabel(created)}' creada.`, false);
        },
        error: (err: unknown) => {
        const msg =
          err instanceof HttpErrorResponse && err.status === 409
            ? 'Ya existe una categoría con ese nombre.'
            : 'No se pudo crear la categoría.';
        this.setFeedback(msg, true);
      },
    });
  }

  openNewProductForm(): void {
    this.editingProductId.set(null);
    const defaultCat = this.categories()[0]?.id ?? '';
    const defaultMargin = Number(
      this.settingsApi.cachedSettings()?.default_margin_percent ?? 30,
    );
    this.productForm.reset({
      code: '',
      name: '',
      category_id: defaultCat,
      initial_stock: 0,
      cost_price_1: 0,
      cost_price_2: null,
      margin_percent: defaultMargin,
      sale_price: 0,
      vat_rate: 21,
    });
    this.suggestedPrice.set(0);
    this.showProductForm.set(true);
  }

  openEditProductForm(product: Product): void {
    this.editingProductId.set(product.id);
    const cost1 = Number(product.cost_price_1);
    const cost2 = product.cost_price_2 !== null ? Number(product.cost_price_2) : null;
    const margin = Number(product.margin_percent);
    const sale = Number(product.sale_price);
    const vat = product.vat_rate !== undefined ? Number(product.vat_rate) : 21;

    this.productForm.reset({
      code: product.code,
      name: product.name,
      category_id: product.category_id ?? '',
      initial_stock: product.current_stock,
      cost_price_1: cost1,
      cost_price_2: cost2,
      margin_percent: margin,
      sale_price: sale,
      vat_rate: vat,
    });
    this.suggestedPrice.set(calculateSuggestedSalePrice(cost1, margin));
    this.showProductForm.set(true);
  }

  closeProductForm(): void {
    this.showProductForm.set(false);
    this.editingProductId.set(null);
  }

  @HostListener('document:keydown.escape')
  onEscapePressed(): void {
    if (this.pendingConfirmation()) {
      return;
    }
    if (this.showProductForm() && !this.isSavingProduct()) {
      this.closeProductForm();
      return;
    }
    if (this.selectedStockProduct() && !this.isAdjustingStock()) {
      this.closeKardexPanel();
    }
  }

  onProductModalBackdrop(event: MouseEvent): void {
    if (event.target === event.currentTarget && !this.isSavingProduct()) {
      this.closeProductForm();
    }
  }

  onKardexModalBackdrop(event: MouseEvent): void {
    if (event.target === event.currentTarget && !this.isAdjustingStock()) {
      this.closeKardexPanel();
    }
  }

  onPricingInputsChanged(): void {
    const cost1 = Number(this.productForm.controls.cost_price_1.value ?? 0);
    const margin = Math.min(99.9, Math.max(0, Number(this.productForm.controls.margin_percent.value ?? 0)));
    const rawSuggested = calculateSuggestedSalePrice(cost1, margin);
    const step = this.settingsApi.cachedSettings()?.price_rounding_step ?? 1;
    const suggested = applyPriceRounding(rawSuggested, step);
    this.suggestedPrice.set(suggested);
    this.productForm.controls.sale_price.setValue(suggested);
  }

  onSalePriceManualChanged(): void {
    const cost1 = Number(this.productForm.controls.cost_price_1.value ?? 0);
    const sale = Number(this.productForm.controls.sale_price.value ?? 0);
    if (sale > 0) {
      const marginOnSale = Math.max(0, Math.min(99.99, calculateMarginOnSale(cost1, sale)));
      this.productForm.controls.margin_percent.setValue(marginOnSale, { emitEvent: false });
    }
  }

  applySuggestedPrice(): void {
    this.productForm.controls.sale_price.setValue(this.suggestedPrice());
  }

  onSaveProduct(): void {
    if (this.productForm.invalid || this.isSavingProduct()) {
      return;
    }

    const raw = this.productForm.getRawValue();
    const cleanCode = raw.code?.trim() ? raw.code.trim() : null;
    const cleanCategoryId = raw.category_id?.trim() ? raw.category_id.trim() : null;
    const safeStock = Math.trunc(Number(raw.initial_stock ?? 0) || 0);
    const safeCost1 = Math.max(0, Number(raw.cost_price_1 ?? 0) || 0);
    const safeMargin = Math.max(0, Number(raw.margin_percent ?? 0) || 0);
    const safeSale = Math.max(0, Number(raw.sale_price ?? 0) || 0);
    const safeVat = Number(raw.vat_rate ?? 21);
    const normalizedCost2 =
      raw.cost_price_2 !== null && raw.cost_price_2 !== undefined && String(raw.cost_price_2) !== ''
        ? Math.max(0, Number(raw.cost_price_2))
        : null;

    this.isSavingProduct.set(true);
    const editId = this.editingProductId();

    const request$ = editId
      ? this.catalogApi.updateProduct(editId, {
          name: (raw.name ?? '').trim(),
          code: cleanCode,
          category_id: cleanCategoryId,
          cost_price_1: safeCost1,
          cost_price_2: normalizedCost2,
          margin_percent: safeMargin,
          sale_price: safeSale,
          vat_rate: safeVat,
          is_active: true,
        })
      : this.catalogApi.createProduct({
          name: (raw.name ?? '').trim(),
          code: cleanCode,
          category_id: cleanCategoryId,
          initial_stock: safeStock,
          cost_price_1: safeCost1,
          cost_price_2: normalizedCost2,
          margin_percent: safeMargin,
          sale_price: safeSale,
          vat_rate: safeVat,
        });

    request$.subscribe({
      next: (saved) => {
        this.isSavingProduct.set(false);
        if (editId) {
          this.products.update((prev) => prev.map((p) => (p.id === saved.id ? saved : p)));
        }
        this.closeProductForm();
        this.loadProducts();
        this.setFeedback(`Producto '${saved.code} - ${saved.name}' guardado.`, false);
      },
      error: (err: unknown) => {
        this.isSavingProduct.set(false);
        this.handleHttpError(err, 'No se pudo guardar el producto.');
      },
    });
  }

  openKardexPanel(product: Product): void {
    this.selectedStockProduct.set(product);
    this.stockForm.reset({ quantity_delta: 1, notes: '' });
    this.loadMovements(product.id);
  }

  closeKardexPanel(): void {
    this.selectedStockProduct.set(null);
    this.stockMovements.set([]);
  }

  onSubmitStockAdjustment(): void {
    const product = this.selectedStockProduct();
    if (!product || this.stockForm.invalid || this.isAdjustingStock()) {
      return;
    }

    const { quantity_delta, notes } = this.stockForm.getRawValue();
    if (Number(quantity_delta) === 0) {
      this.setFeedback('La cantidad de ajuste debe ser distinta de cero (ej. 10 o -2).', true);
      return;
    }

    this.isAdjustingStock.set(true);
    this.catalogApi
      .adjustStock(product.id, {
        quantity_delta: Number(quantity_delta),
        notes: notes.trim() || null,
      })
      .subscribe({
        next: (updatedProduct) => {
          this.isAdjustingStock.set(false);
          this.selectedStockProduct.set(updatedProduct);
          this.stockForm.reset({ quantity_delta: 1, notes: '' });
          this.loadProducts();
          this.loadMovements(updatedProduct.id);
          this.setFeedback(
            `Stock de '${updatedProduct.name}' actualizado a ${updatedProduct.current_stock} unidades.`,
            false,
          );
        },
        error: (err: unknown) => {
          this.isAdjustingStock.set(false);
          this.handleHttpError(err, 'No se pudo registrar el ajuste de stock.');
        },
      });
  }

  isSecondCostCheaper(product: Product): boolean {
    if (product.cost_price_2 === null) {
      return false;
    }
    return (
      Number(product.cost_price_2) > 0 &&
      Number(product.cost_price_2) < Number(product.cost_price_1)
    );
  }

  private loadMovements(productId: string): void {
    this.catalogApi.listStockMovements(productId).subscribe({
      next: (items) => this.stockMovements.set(items),
    });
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
