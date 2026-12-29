import { Component, ElementRef, computed, input, output, signal, viewChild } from '@angular/core';

export interface PartyOption {
  id: string;
  name: string;
  tax_id?: string | null;
  detail?: string | null;
}

function normalizeText(value: string): string {
  return value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .trim();
}

@Component({
  selector: 'app-party-autocomplete',
  template: `
    <div class="pac-root">
      <div class="pac-input-wrap">
        <input
          type="text"
          class="pac-input"
          [value]="displayValue()"
          [placeholder]="placeholder()"
          autocomplete="off"
          (focus)="onFocus($event)"
          (input)="onInput($event)"
          (keydown)="onKeyDown($event)"
          (blur)="closeDropdown()"
        />
        @if (selectedItem() && !isOpen()) {
          <button
            type="button"
            class="pac-clear"
            title="Cambiar selección"
            (mousedown)="$event.preventDefault(); clearAndFocus()"
          >
            ✕
          </button>
        }
      </div>

      @if (isOpen()) {
        <ul #menuList class="pac-menu" role="listbox">
          @for (item of filteredItems(); track item.id; let idx = $index) {
            <li
              class="pac-item"
              [class.active]="idx === activeIndex()"
              role="option"
              (mouseenter)="activeIndex.set(idx)"
              (mousedown)="$event.preventDefault(); chooseItem(item)"
            >
              <span class="pac-name">{{ item.name }}</span>
              @if (item.tax_id || item.detail) {
                <span class="pac-meta">{{ item.tax_id || item.detail }}</span>
              }
            </li>
          }

          @if (filteredItems().length === 0 && query().trim().length === 0) {
            <li class="pac-empty">{{ emptyMessage() }}</li>
          }

          @if (canQuickCreate()) {
            <li
              class="pac-create"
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
    .pac-root {
      position: relative;
      width: 100%;
    }

    .pac-input-wrap {
      position: relative;
      display: flex;
      align-items: center;
    }

    .pac-input {
      width: 100%;
      padding: 0.55rem 1.8rem 0.55rem 0.7rem;
      border: 1px solid var(--dc-border);
      border-radius: 7px;
      font-size: 0.9rem;
      background: #fff;
    }

    .pac-input:focus {
      outline: none;
      border-color: var(--dc-topbar-bg);
      box-shadow: 0 0 0 2px rgba(92, 59, 88, 0.14);
    }

    .pac-clear {
      position: absolute;
      right: 0.4rem;
      border: none;
      background: transparent;
      color: var(--dc-muted);
      cursor: pointer;
      font-size: 0.78rem;
      padding: 0.15rem 0.3rem;
    }

    .pac-menu {
      position: absolute;
      top: calc(100% + 4px);
      left: 0;
      right: 0;
      z-index: 60;
      margin: 0;
      padding: 0.3rem 0;
      list-style: none;
      background: #ffffff;
      border: 1px solid var(--dc-border);
      border-radius: 8px;
      box-shadow: 0 10px 24px rgba(15, 23, 42, 0.16);
      max-height: 230px;
      overflow-y: auto;
    }

    .pac-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 0.5rem;
      padding: 0.48rem 0.75rem;
      cursor: pointer;
      font-size: 0.86rem;
    }

    .pac-item.active,
    .pac-item:hover {
      background: #f3e8ff;
    }

    .pac-name {
      font-weight: 600;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    .pac-meta {
      font-size: 0.78rem;
      color: var(--dc-muted);
      white-space: nowrap;
    }

    .pac-create {
      padding: 0.5rem 0.75rem;
      font-size: 0.84rem;
      font-weight: 600;
      color: var(--dc-accent);
      border-top: 1px solid var(--dc-border);
      cursor: pointer;
    }

    .pac-create:hover {
      background: #f0fdfa;
    }

    .pac-empty {
      padding: 0.55rem 0.75rem;
      font-size: 0.82rem;
      color: var(--dc-muted);
    }
  `,
})
export class PartyAutocompleteComponent {
  readonly items = input.required<PartyOption[]>();
  readonly selectedId = input<string>('');
  readonly placeholder = input<string>('Escriba el nombre para buscar...');
  readonly emptyMessage = input<string>('Sin registros cargados.');

  readonly itemSelected = output<PartyOption>();
  readonly quickCreate = output<string>();
  readonly menuListRef = viewChild<ElementRef<HTMLUListElement>>('menuList');

  readonly isOpen = signal(false);
  readonly query = signal('');
  readonly activeIndex = signal(0);

  readonly selectedItem = computed(() => {
    const id = this.selectedId();
    if (!id) {
      return null;
    }
    return this.items().find((i) => i.id === id) ?? null;
  });

  readonly displayValue = computed(() => {
    if (this.isOpen()) {
      return this.query();
    }
    return this.selectedItem()?.name ?? '';
  });

  readonly filteredItems = computed(() => {
    const all = this.items();
    const q = normalizeText(this.query());
    if (!q) {
      return all.slice(0, 40);
    }

    const scored: { item: PartyOption; score: number }[] = [];
    for (const item of all) {
      const nameNorm = normalizeText(item.name);
      const taxNorm = normalizeText(item.tax_id ?? '');
      if (nameNorm === q || (taxNorm && taxNorm === q)) {
        scored.push({ item, score: 0 });
      } else if (nameNorm.startsWith(q) || (taxNorm && taxNorm.startsWith(q))) {
        scored.push({ item, score: 1 });
      } else if (nameNorm.includes(q) || (taxNorm && taxNorm.includes(q))) {
        scored.push({ item, score: 2 });
      }
    }
    scored.sort((a, b) => a.score - b.score || a.item.name.localeCompare(b.item.name, 'es'));
    return scored.slice(0, 50).map((s) => s.item);
  });

  readonly canQuickCreate = computed(() => {
    const clean = this.query().trim();
    if (clean.length < 2) {
      return false;
    }
    const norm = normalizeText(clean);
    return !this.items().some((i) => normalizeText(i.name) === norm);
  });

  onFocus(event: FocusEvent): void {
    const sel = this.selectedItem();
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
  }

  onKeyDown(event: KeyboardEvent): void {
    const list = this.filteredItems();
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
      if (this.isOpen()) {
        event.preventDefault();
        event.stopPropagation();
        const chosen = list[this.activeIndex()];
        if (chosen) {
          this.chooseItem(chosen);
        } else if (this.canQuickCreate()) {
          this.requestQuickCreate();
        }
      }
    } else if (event.key === 'Escape') {
      if (this.isOpen()) {
        event.stopPropagation();
        this.closeDropdown();
      }
    }
  }

  chooseItem(item: PartyOption): void {
    this.itemSelected.emit(item);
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

  private scrollActiveIntoView(): void {
    setTimeout(() => {
      const menu = this.menuListRef()?.nativeElement;
      if (!menu) {
        return;
      }
      const items = menu.querySelectorAll<HTMLElement>('.pac-item');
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
