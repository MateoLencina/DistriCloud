import { CurrencyPipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, HostListener, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { CatalogApiService } from '../../core/catalog/catalog-api.service';
import { Category, Product } from '../../core/catalog/catalog.models';
import { PromotionsApiService } from '../../core/promotions/promotions-api.service';
import {
  Promotion,
  PromotionStatus,
  PromotionType,
  SavePromotionRequest,
  buildWhatsAppOffersMessage,
  describePromotionRule,
  localIsoDate,
  promotionTypeLabel,
} from '../../core/promotions/promotions.models';
import { SettingsApiService } from '../../core/settings/settings-api.service';
import {
  ConfirmDialogComponent,
  ConfirmDialogState,
} from '../../shared/confirm-dialog.component';
import { ProductAutocompleteComponent } from '../../shared/product-autocomplete.component';
import { compareText, createTableSorter } from '../../shared/table-sort';

function addDaysIso(baseDate: Date, days: number): string {
  const copy = new Date(baseDate.getFullYear(), baseDate.getMonth(), baseDate.getDate());
  copy.setDate(copy.getDate() + days);
  return localIsoDate(copy);
}

@Component({
  selector: 'app-promotions',
  imports: [
    FormsModule,
    CurrencyPipe,
    ConfirmDialogComponent,
    ProductAutocompleteComponent,
  ],
  templateUrl: './promotions.component.html',
  styles: `
    .promos-page {
      display: flex;
      flex-direction: column;
      gap: 1.15rem;
    }

    .action-bar {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 1rem;
      flex-wrap: wrap;
    }

    .module-tag {
      display: inline-block;
      font-size: 0.75rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--dc-accent);
      margin-bottom: 0.2rem;
    }

    h1 {
      margin: 0 0 0.25rem;
      font-size: 1.4rem;
    }

    .subtitle {
      margin: 0;
      color: var(--dc-muted);
      font-size: 0.89rem;
    }

    .header-actions {
      display: flex;
      align-items: center;
      gap: 0.6rem;
      flex-wrap: wrap;
    }

    .panel-card {
      background: var(--dc-surface);
      border: 1px solid var(--dc-border);
      border-radius: 10px;
      padding: 1.25rem;
    }

    .panel-top {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 0.75rem;
      flex-wrap: wrap;
      margin-bottom: 0.85rem;
    }

    .panel-top h2 {
      margin: 0;
      font-size: 1.08rem;
    }

    .form-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
      gap: 0.85rem;
      margin-top: 0.85rem;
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

    .field input,
    .field select {
      padding: 0.5rem 0.65rem;
      border-radius: 7px;
      border: 1px solid var(--dc-border);
      font-size: 0.88rem;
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
      padding: 0.25rem 0.55rem;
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
      margin-top: 0.8rem;
    }

    .erp-table th,
    .erp-table td {
      padding: 0.6rem 0.5rem;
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
      padding: 0.18rem 0.52rem;
      border-radius: 999px;
    }
  `,
})
export class PromotionsComponent implements OnInit {
  private readonly promosApi = inject(PromotionsApiService);
  private readonly catalogApi = inject(CatalogApiService);
  private readonly settingsApi = inject(SettingsApiService);

  readonly promotions = signal<Promotion[]>([]);
  readonly products = signal<Product[]>([]);
  readonly categories = signal<Category[]>([]);

  readonly feedback = signal<{ text: string; isError: boolean } | null>(null);
  readonly isSubmitting = signal(false);
  readonly pendingConfirmation = signal<ConfirmDialogState | null>(null);
  readonly whatsappPreviewText = signal<string | null>(null);

  readonly statusFilter = signal<'ALL' | PromotionStatus>('ALL');
  searchQuery = '';

  // Modal Crear / Editar Promo
  readonly showPromoModal = signal(false);
  readonly editingPromoId = signal<string | null>(null);
  promoName = '';
  promoType: PromotionType = 'TEMPORARY_PRICE';
  startDate = localIsoDate();
  endDate = addDaysIso(new Date(), 7);
  noEndDate = false;
  selectedProductId = '';
  selectedCategoryId = '';
  promoPrice = 0;
  minQuantity = 12;
  packPrice = 0;
  payQuantity = 5;
  discountPercent = 10;
  thresholdAmount = 50000;
  promoNotes = '';

  readonly activeCount = computed(
    () => this.promotions().filter((p) => p.status === 'ACTIVE').length,
  );
  readonly scheduledCount = computed(
    () => this.promotions().filter((p) => p.status === 'SCHEDULED').length,
  );
  readonly inactiveOrExpiredCount = computed(
    () =>
      this.promotions().filter((p) => p.status === 'PAUSED' || p.status === 'EXPIRED').length,
  );

  readonly selectedProduct = computed(
    () => this.products().find((p) => p.id === this.selectedProductId) ?? null,
  );

  readonly promoSorter = createTableSorter<
    Promotion,
    'name' | 'type' | 'rule' | 'dates' | 'status'
  >({
    name: (a, b, f) => compareText(a.name, b.name) * f,
    type: (a, b, f) =>
      compareText(this.typeLabel(a.promotion_type), this.typeLabel(b.promotion_type)) * f,
    rule: (a, b, f) => compareText(this.ruleSummary(a), this.ruleSummary(b)) * f,
    dates: (a, b, f) => compareText(a.start_date, b.start_date) * f,
    status: (a, b, f) =>
      compareText(this.statusLabel(a.status), this.statusLabel(b.status)) * f,
  });

  readonly filteredPromotions = computed(() => {
    const status = this.statusFilter();
    const q = this.searchQuery.trim().toLowerCase();
    const list = this.promotions().filter((p) => {
      if (status !== 'ALL' && p.status !== status) {
        return false;
      }
      if (!q) {
        return true;
      }
      return (
        p.name.toLowerCase().includes(q) ||
        (p.product_name ?? '').toLowerCase().includes(q) ||
        (p.product_code ?? '').toLowerCase().includes(q) ||
        (p.category_name ?? '').toLowerCase().includes(q)
      );
    });
    return this.promoSorter.sort(list);
  });

  ngOnInit(): void {
    this.loadData();
  }

  loadData(): void {
    this.promosApi.listPromotions(false).subscribe({
      next: (items) => this.promotions.set(items),
      error: (err: unknown) =>
        this.handleHttpError(err, 'No se pudieron cargar las promociones.'),
    });
    this.catalogApi.listProducts().subscribe({
      next: (prods) => this.products.set(prods),
    });
    this.catalogApi.listCategories().subscribe({
      next: (cats) => {
        this.categories.set(cats);
        if (!this.selectedCategoryId && cats.length > 0) {
          this.selectedCategoryId = cats[0].id;
        }
      },
    });
  }

  openNewPromoModal(presetType: PromotionType = 'TEMPORARY_PRICE'): void {
    this.editingPromoId.set(null);
    this.promoType = presetType;
    this.promoName = '';
    const now = new Date();
    this.startDate = localIsoDate(now);
    this.endDate = addDaysIso(now, 7);
    this.noEndDate = presetType === 'BULK_PRICE' || presetType === 'ORDER_THRESHOLD_DISCOUNT';
    this.selectedProductId = '';
    this.selectedCategoryId = this.categories()[0]?.id ?? '';
    this.promoPrice = 0;
    this.minQuantity = presetType === 'BUY_X_PAY_Y' ? 6 : 12;
    this.packPrice = 0;
    this.payQuantity = 5;
    this.discountPercent = presetType === 'ORDER_THRESHOLD_DISCOUNT' ? 5 : 10;
    this.thresholdAmount = 50000;
    this.promoNotes = '';
    this.showPromoModal.set(true);
  }

  openEditPromoModal(promo: Promotion): void {
    this.editingPromoId.set(promo.id);
    this.promoName = promo.name;
    this.promoType = promo.promotion_type;
    this.startDate = promo.start_date;
    this.noEndDate = promo.end_date === null;
    this.endDate = promo.end_date ?? addDaysIso(new Date(), 7);
    this.selectedProductId = promo.product_id ?? '';
    this.selectedCategoryId = promo.category_id ?? this.categories()[0]?.id ?? '';
    this.promoPrice = Number(promo.promo_price ?? 0);
    this.minQuantity = promo.min_quantity ?? 12;
    this.packPrice = Number(promo.pack_price ?? 0);
    this.payQuantity = promo.pay_quantity ?? 5;
    this.discountPercent = Number(promo.discount_percent ?? 10);
    this.thresholdAmount = Number(promo.threshold_amount ?? 50000);
    this.promoNotes = promo.notes ?? '';
    this.showPromoModal.set(true);
  }

  closePromoModal(): void {
    this.showPromoModal.set(false);
    this.editingPromoId.set(null);
  }

  @HostListener('document:keydown.escape')
  onEscape(): void {
    if (this.pendingConfirmation()) {
      return;
    }
    if (this.whatsappPreviewText() !== null) {
      this.whatsappPreviewText.set(null);
      return;
    }
    if (this.showPromoModal() && !this.isSubmitting()) {
      this.closePromoModal();
    }
  }

  onModalBackdrop(event: MouseEvent): void {
    if (event.target === event.currentTarget && !this.isSubmitting()) {
      this.closePromoModal();
    }
  }

  onPromoTypeChanged(nextType: PromotionType): void {
    this.promoType = nextType;
    if (nextType === 'BUY_X_PAY_Y' && this.minQuantity < 2) {
      this.minQuantity = 6;
      this.payQuantity = 5;
    } else if (nextType === 'BULK_PRICE' && this.minQuantity < 2) {
      this.minQuantity = 12;
    }
  }

  onProductPicked(prod: Product): void {
    this.selectedProductId = prod.id;
    const base = Number(prod.sale_price) || 0;
    if (this.promoType === 'TEMPORARY_PRICE' && this.promoPrice <= 0 && base > 0) {
      this.promoPrice = Math.round(base * 0.9);
    }
    if (this.promoType === 'BULK_PRICE' && this.packPrice <= 0 && base > 0) {
      this.packPrice = Math.round(base * this.minQuantity * 0.85);
    }
    if (!this.promoName.trim()) {
      if (this.promoType === 'TEMPORARY_PRICE') {
        this.promoName = `Oferta ${prod.name}`;
      } else if (this.promoType === 'BULK_PRICE') {
        this.promoName = `Bulto x${this.minQuantity} ${prod.name}`;
      } else if (this.promoType === 'BUY_X_PAY_Y') {
        this.promoName = `Promo ${this.minQuantity}x${this.payQuantity} ${prod.name}`;
      }
    }
  }

  applyDurationDays(days: number | 'MONTH' | 'NONE'): void {
    const now = new Date();
    this.startDate = localIsoDate(now);
    if (days === 'NONE') {
      this.noEndDate = true;
      return;
    }
    this.noEndDate = false;
    if (days === 'MONTH') {
      const lastDay = new Date(now.getFullYear(), now.getMonth() + 1, 0);
      this.endDate = localIsoDate(lastDay);
      return;
    }
    this.endDate = addDaysIso(now, days);
  }

  canSavePromo(): boolean {
    if (this.isSubmitting() || this.promoName.trim().length < 2 || !this.startDate) {
      return false;
    }
    if (!this.noEndDate && (!this.endDate || this.endDate < this.startDate)) {
      return false;
    }
    switch (this.promoType) {
      case 'TEMPORARY_PRICE':
        return Boolean(this.selectedProductId) && Number(this.promoPrice) > 0;
      case 'BULK_PRICE':
        return (
          Boolean(this.selectedProductId) &&
          Number(this.minQuantity) >= 2 &&
          Number(this.packPrice) > 0
        );
      case 'BUY_X_PAY_Y':
        return (
          Boolean(this.selectedProductId) &&
          Number(this.minQuantity) >= 2 &&
          Number(this.payQuantity) >= 1 &&
          Number(this.payQuantity) < Number(this.minQuantity)
        );
      case 'CATEGORY_DISCOUNT':
        return (
          Boolean(this.selectedCategoryId) &&
          Number(this.discountPercent) > 0 &&
          Number(this.discountPercent) <= 100
        );
      case 'ORDER_THRESHOLD_DISCOUNT':
        return (
          Number(this.thresholdAmount) > 0 &&
          Number(this.discountPercent) > 0 &&
          Number(this.discountPercent) <= 100
        );
    }
  }

  onSubmitPromo(): void {
    if (!this.canSavePromo()) {
      return;
    }
    const payload: SavePromotionRequest = {
      name: this.promoName.trim(),
      promotion_type: this.promoType,
      start_date: this.startDate,
      end_date: this.noEndDate ? null : this.endDate,
      is_active: true,
      product_id:
        this.promoType === 'TEMPORARY_PRICE' ||
        this.promoType === 'BULK_PRICE' ||
        this.promoType === 'BUY_X_PAY_Y'
          ? this.selectedProductId
          : null,
      category_id: this.promoType === 'CATEGORY_DISCOUNT' ? this.selectedCategoryId : null,
      promo_price: this.promoType === 'TEMPORARY_PRICE' ? Number(this.promoPrice) : null,
      min_quantity:
        this.promoType === 'BULK_PRICE' || this.promoType === 'BUY_X_PAY_Y'
          ? Math.trunc(Number(this.minQuantity))
          : null,
      pack_price: this.promoType === 'BULK_PRICE' ? Number(this.packPrice) : null,
      pay_quantity:
        this.promoType === 'BUY_X_PAY_Y' ? Math.trunc(Number(this.payQuantity)) : null,
      discount_percent:
        this.promoType === 'CATEGORY_DISCOUNT' || this.promoType === 'ORDER_THRESHOLD_DISCOUNT'
          ? Number(this.discountPercent)
          : null,
      threshold_amount:
        this.promoType === 'ORDER_THRESHOLD_DISCOUNT' ? Number(this.thresholdAmount) : null,
      notes: this.promoNotes.trim() || null,
    };

    this.isSubmitting.set(true);
    const editId = this.editingPromoId();
    const req$ = editId
      ? this.promosApi.updatePromotion(editId, payload)
      : this.promosApi.createPromotion(payload);

    req$.subscribe({
      next: (saved) => {
        this.isSubmitting.set(false);
        this.closePromoModal();
        this.promotions.update((prev) => {
          const exists = prev.some((p) => p.id === saved.id);
          return exists ? prev.map((p) => (p.id === saved.id ? saved : p)) : [saved, ...prev];
        });
        this.setFeedback(
          editId
            ? `Promoción "${saved.name}" actualizada.`
            : `Promoción "${saved.name}" creada y lista para aplicarse en Ventas.`,
          false,
        );
      },
      error: (err: unknown) => {
        this.isSubmitting.set(false);
        this.handleHttpError(err, 'No se pudo guardar la promoción.');
      },
    });
  }

  onToggleActive(promo: Promotion): void {
    this.promosApi.setPromotionStatus(promo.id, !promo.is_active).subscribe({
      next: (updated) => {
        this.promotions.update((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
        this.setFeedback(
          `Promoción "${updated.name}" ${updated.is_active ? 'activada' : 'pausada'}.`,
          false,
        );
      },
      error: (err: unknown) =>
        this.handleHttpError(err, 'No se pudo actualizar el estado de la promoción.'),
    });
  }

  requestDeletePromo(promo: Promotion): void {
    this.pendingConfirmation.set({
      title: 'Eliminar promoción',
      message: `¿Estás seguro de que querés eliminar la promoción "${promo.name}"?`,
      confirmLabel: 'Sí, eliminar',
      cancelLabel: 'No',
      onConfirm: () => {
        this.promosApi.deletePromotion(promo.id).subscribe({
          next: () => {
            this.promotions.update((prev) => prev.filter((p) => p.id !== promo.id));
            this.setFeedback(`Promoción "${promo.name}" eliminada.`, false);
          },
          error: (err: unknown) =>
            this.handleHttpError(err, 'No se pudo eliminar la promoción.'),
        });
      },
    });
  }

  async copyWhatsAppSummary(): Promise<void> {
    const msg = buildWhatsAppOffersMessage(
      this.settingsApi.companyName(),
      this.promotions(),
    );
    if (!msg) {
      this.setFeedback('No hay ofertas vigentes hoy para armar el resumen.', true);
      return;
    }
    this.whatsappPreviewText.set(msg);
    if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
      try {
        await navigator.clipboard.writeText(msg);
        this.setFeedback(
          '¡Resumen de ofertas vigentes copiado al portapapeles! Listo para pegar en WhatsApp.',
          false,
        );
      } catch {
        // El usuario igual ve el cuadro listo para copiar manualmente
      }
    }
  }

  executeConfirmedAction(): void {
    const state = this.pendingConfirmation();
    this.pendingConfirmation.set(null);
    state?.onConfirm();
  }

  dismissConfirmation(): void {
    this.pendingConfirmation.set(null);
  }

  typeLabel(type: PromotionType): string {
    return promotionTypeLabel(type);
  }

  ruleSummary(promo: Promotion): string {
    return describePromotionRule(promo);
  }

  statusLabel(st: PromotionStatus): string {
    const labels: Record<PromotionStatus, string> = {
      ACTIVE: 'Vigente hoy',
      SCHEDULED: 'Programada',
      PAUSED: 'Pausada',
      EXPIRED: 'Vencida',
    };
    return labels[st];
  }

  unitBulkPreview(): number {
    if (this.minQuantity <= 0 || this.packPrice <= 0) {
      return 0;
    }
    return Math.round((this.packPrice / this.minQuantity + Number.EPSILON) * 100) / 100;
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
