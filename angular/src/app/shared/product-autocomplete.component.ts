import { CurrencyPipe } from '@angular/common';
import { Component, ElementRef, computed, input, output, signal, viewChild } from '@angular/core';
import { Product } from '../core/catalog/catalog.models';
import { Promotion, isPromotionEffectiveToday } from '../core/promotions/promotions.models';

function normalizeText(value: string): string {
  return value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .trim();
}

@Component({
  selector: 'app-product-autocomplete',
  imports: [CurrencyPipe],
  template: `
    <div class="ac-root">
      <div class="ac-input-wrap">
        <input
          #searchInput
          type="text"
          class="ac-input"
          [value]="displayValue()"
          [placeholder]="placeholder()"
          autocomplete="off"
          (focus)="onFocus($event)"
          (input)="onInput($event)"
          (keydown)="onKeyDown($event)"
          (blur)="closeDropdown()"
        />
        @if (selectedProduct() && !isOpen()) {
          <button
            type="button"
            class="ac-clear"
            title="Cambiar producto"
            (mousedown)="$event.preventDefault(); clearAndFocus()"
          >
            ✕
          </button>
        }
      </div>

      @if (isOpen()) {
        <ul #menuList class="ac-menu" role="listbox">
          @for (prod of filteredProducts(); track prod.id; let idx = $index) {
            <li
              class="ac-item"
              [class.active]="idx === activeIndex()"
              role="option"
              (mouseenter)="activeIndex.set(idx)"
              (mousedown)="$event.preventDefault(); chooseProduct(prod)"
            >
              <div class="ac-main">
                <code class="ac-code">{{ prod.code }}</code>
                <span class="ac-name">{{ prod.name }}</span>
                @if (priceMode() === 'sale' && promoBadgeFor(prod); as badge) {
                  <span class="ac-promo-tag">{{ badge }}</span>
                }
              </div>
              <div class="ac-meta">
                <span class="ac-stock" [class.neg]="prod.current_stock <= 0">
                  {{ prod.current_stock }} u.
                </span>
                <strong>
                  {{
                    effectiveDisplayPrice(prod)
                      | currency: 'ARS' : 'symbol-narrow' : '1.0-2'
                  }}
                </strong>
              </div>
            </li>
          }

          @if (filteredProducts().length === 0 && query().trim().length === 0) {
            <li class="ac-empty">No hay productos cargados en el catálogo.</li>
          }

          @if (canQuickCreate()) {
            <li
              class="ac-create"
              (mousedown)="$event.preventDefault(); requestQuickCreate()"
            >
              + Crear "{{ query().trim() }}"
            </li>
          }
        </ul>
      }
    </div>
  `,
  styles: `
    .ac-root {
      position: relative;
      width: 100%;
      min-width: 230px;
    }

    .ac-input-wrap {
      position: relative;
      display: flex;
      align-items: center;
    }

    .ac-input {
      width: 100%;
      padding: 0.5rem 1.8rem 0.5rem 0.65rem;
      border: 1px solid var(--dc-border);
      border-radius: 7px;
      font-size: 0.88rem;
      background: #fff;
    }

    .ac-input:focus {
      outline: none;
      border-color: var(--dc-topbar-bg);
      box-shadow: 0 0 0 2px rgba(92, 59, 88, 0.14);
    }

    .ac-clear {
      position: absolute;
      right: 0.4rem;
      border: none;
      background: transparent;
      color: var(--dc-muted);
      cursor: pointer;
      font-size: 0.78rem;
      padding: 0.15rem 0.3rem;
    }

    .ac-menu {
      position: absolute;
      top: calc(100% + 4px);
      left: 0;
      right: 0;
      z-index: 50;
      margin: 0;
      padding: 0.3rem 0;
      list-style: none;
      background: #ffffff;
      border: 1px solid var(--dc-border);
      border-radius: 8px;
      box-shadow: 0 10px 24px rgba(15, 23, 42, 0.14);
      max-height: 250px;
      overflow-y: auto;
    }

    .ac-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 0.5rem;
      padding: 0.48rem 0.7rem;
      cursor: pointer;
      font-size: 0.85rem;
    }

    .ac-item.active,
    .ac-item:hover {
      background: #f3e8ff;
    }

    .ac-main {
      display: flex;
      align-items: center;
      gap: 0.45rem;
      overflow: hidden;
    }

    .ac-code {
      background: #f1f5f9;
      padding: 0.1rem 0.38rem;
      border-radius: 4px;
      font-size: 0.77rem;
      color: var(--dc-topbar-bg);
      font-weight: 700;
    }

    .ac-name {
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .ac-promo-tag {
      font-size: 0.7rem;
      font-weight: 700;
      padding: 0.08rem 0.38rem;
      border-radius: 999px;
      background: #fef3c7;
      color: #b45309;
      white-space: nowrap;
    }

    .ac-meta {
      display: flex;
      align-items: center;
      gap: 0.45rem;
      font-size: 0.78rem;
      white-space: nowrap;
    }

    .ac-stock {
      color: #059669;
    }

    .ac-stock.neg {
      color: #dc2626;
    }

    .ac-create {
      padding: 0.5rem 0.75rem;
      font-size: 0.84rem;
      font-weight: 600;
      color: var(--dc-accent);
      border-top: 1px solid var(--dc-border);
      cursor: pointer;
    }

    .ac-create:hover {
      background: #f0fdfa;
    }

    .ac-empty {
      padding: 0.55rem 0.75rem;
      font-size: 0.82rem;
      color: var(--dc-muted);
    }
  `,
})
export class ProductAutocompleteComponent {
  readonly products = input.required<Product[]>();
  readonly selectedProductId = input<string>('');
  readonly priceMode = input<'sale' | 'cost'>('sale');
  readonly promotions = input<Promotion[]>([]);
  readonly placeholder = input<string>('Escriba código o nombre para buscar un producto...');

  readonly productSelected = output<Product>();
  readonly quickCreate = output<string>();
  readonly enterAdvance = output<void>();

  readonly searchInputRef = viewChild<ElementRef<HTMLInputElement>>('searchInput');
  readonly menuListRef = viewChild<ElementRef<HTMLUListElement>>('menuList');

  readonly isOpen = signal(false);
  readonly query = signal('');
  readonly activeIndex = signal(0);

  readonly selectedProduct = computed(() => {
    const id = this.selectedProductId();
    if (!id) {
      return null;
    }
    return this.products().find((p) => p.id === id) ?? null;
  });

  readonly displayValue = computed(() => {
    if (this.isOpen()) {
      return this.query();
    }
    const sel = this.selectedProduct();
    return sel ? `${sel.code} - ${sel.name}` : '';
  });

  readonly filteredProducts = computed(() => {
    const all = this.products();
    const q = normalizeText(this.query());
    if (!q) {
      return all.slice(0, 40);
    }

    const scored: { prod: Product; score: number }[] = [];
    for (const prod of all) {
      const codeNorm = normalizeText(prod.code);
      const nameNorm = normalizeText(prod.name);
      if (codeNorm === q) {
        scored.push({ prod, score: 0 });
      } else if (codeNorm.startsWith(q) || nameNorm.startsWith(q)) {
        scored.push({ prod, score: 1 });
      } else if (nameNorm.includes(q) || codeNorm.includes(q)) {
        scored.push({ prod, score: 2 });
      }
    }
    scored.sort((a, b) => a.score - b.score || a.prod.name.localeCompare(b.prod.name));
    return scored.slice(0, 50).map((s) => s.prod);
  });

  readonly canQuickCreate = computed(() => {
    const clean = this.query().trim();
    if (clean.length < 2) {
      return false;
    }
    const norm = normalizeText(clean);
    return !this.products().some((p) => normalizeText(p.name) === norm);
  });

  effectiveDisplayPrice(prod: Product): string | number {
    if (this.priceMode() !== 'sale') {
      return prod.cost_price_1;
    }
    const activeTemp = this.promotions().filter(
      (p) =>
        p.promotion_type === 'TEMPORARY_PRICE' &&
        p.product_id === prod.id &&
        p.promo_price !== null &&
        isPromotionEffectiveToday(p),
    );
    if (activeTemp.length > 0) {
      return Math.min(...activeTemp.map((p) => Number(p.promo_price)));
    }
    return prod.sale_price;
  }

  promoBadgeFor(prod: Product): string | null {
    const promos = this.promotions().filter((p) => isPromotionEffectiveToday(p));
    if (promos.length === 0) {
      return null;
    }
    const direct = promos.find((p) => p.product_id === prod.id);
    if (direct) {
      if (direct.promotion_type === 'TEMPORARY_PRICE') return '🔥 Oferta';
      if (direct.promotion_type === 'BULK_PRICE') return `📦 Bulto x${direct.min_quantity}`;
      if (direct.promotion_type === 'BUY_X_PAY_Y') {
        return `🎁 ${direct.min_quantity}x${direct.pay_quantity}`;
      }
    }
    if (prod.category_id) {
      const cat = promos.find(
        (p) => p.promotion_type === 'CATEGORY_DISCOUNT' && p.category_id === prod.category_id,
      );
      if (cat) {
        return `🏷️ -${Number(cat.discount_percent)}%`;
      }
    }
    return null;
  }

  onFocus(event: FocusEvent): void {
    const sel = this.selectedProduct();
    this.query.set(sel ? sel.name : '');
    this.activeIndex.set(0);
    this.isOpen.set(true);
    const target = event.target as HTMLInputElement | null;
    if (target && sel) {
      setTimeout(() => target.select(), 0);
    }
  }

  onInput(event: Event): void {
    const val = (event.target as HTMLInputElement).value;
    this.query.set(val);
    this.activeIndex.set(0);
    this.isOpen.set(true);
    this.scrollActiveIntoView();
  }

  onKeyDown(event: KeyboardEvent): void {
    const list = this.filteredProducts();
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      this.isOpen.set(true);
      if (list.length > 0) {
        this.activeIndex.update((i) => (i + 1) % list.length);
        this.scrollActiveIntoView();
      }
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      this.isOpen.set(true);
      if (list.length > 0) {
        this.activeIndex.update((i) => (i - 1 + list.length) % list.length);
        this.scrollActiveIntoView();
      }
    } else if (event.key === 'Enter') {
      event.preventDefault();
      event.stopPropagation();
      if (this.isOpen()) {
        const chosen = list[this.activeIndex()];
        if (chosen) {
          const alreadySame = this.selectedProduct()?.id === chosen.id;
          this.chooseProduct(chosen);
          if (alreadySame) {
            this.enterAdvance.emit();
          }
        } else if (this.canQuickCreate()) {
          this.requestQuickCreate();
        }
      } else if (this.selectedProduct()) {
        this.enterAdvance.emit();
      }
    } else if (event.key === 'Escape') {
      if (this.isOpen()) {
        event.stopPropagation();
        this.closeDropdown();
      }
    }
  }

  chooseProduct(prod: Product): void {
    this.productSelected.emit(prod);
    this.query.set('');
    this.isOpen.set(false);
  }

  clearAndFocus(): void {
    this.query.set('');
    this.activeIndex.set(0);
    this.isOpen.set(true);
  }

  requestQuickCreate(): void {
    const clean = this.query().trim();
    if (clean.length < 2) {
      return;
    }
    this.quickCreate.emit(clean);
    this.query.set('');
    this.isOpen.set(false);
  }

  closeDropdown(): void {
    this.isOpen.set(false);
  }

  focusInput(): void {
    this.searchInputRef()?.nativeElement.focus();
  }

  private scrollActiveIntoView(): void {
    setTimeout(() => {
      const menu = this.menuListRef()?.nativeElement;
      if (!menu) {
        return;
      }
      const items = menu.querySelectorAll<HTMLElement>('.ac-item');
      const activeEl = items[this.activeIndex()];
      if (!activeEl) {
        return;
      }
      if (typeof activeEl.scrollIntoView === 'function') {
        activeEl.scrollIntoView({ block: 'nearest' });
      }
      const top = activeEl.offsetTop;
      const bottom = top + activeEl.offsetHeight;
      if (top < menu.scrollTop) {
        menu.scrollTop = top;
      } else if (bottom > menu.scrollTop + menu.clientHeight) {
        menu.scrollTop = bottom - menu.clientHeight;
      }
    }, 0);
  }
}
