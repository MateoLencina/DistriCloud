import { Component, computed, input } from '@angular/core';

@Component({
  selector: 'app-stock-availability-badge',
  template: `
    <span
      class="stock-icon"
      [class.sufficient]="isSufficient()"
      [class.insufficient]="!isSufficient()"
      [attr.title]="tooltipText()"
      role="img"
      [attr.aria-label]="tooltipText()"
    >
      <svg viewBox="0 0 20 16" width="17" height="14" aria-hidden="true">
        <path
          d="M1 14V7.5L5.5 10L10.5 3.5L14.5 7.5L19 2V14H1Z"
          fill="currentColor"
          fill-opacity="0.25"
        />
        <path
          d="M1 14H19M1 8L5.5 10.2L10.5 3.8L14.5 7.8L19 2.2"
          stroke="currentColor"
          stroke-width="2"
          stroke-linecap="round"
          stroke-linejoin="round"
          fill="none"
        />
      </svg>
    </span>
  `,
  styles: `
    .stock-icon {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      vertical-align: middle;
      padding: 0.15rem 0.25rem;
      border-radius: 4px;
      cursor: help;
    }

    .sufficient {
      color: #10b981;
    }

    .insufficient {
      color: #ef4444;
    }
  `,
})
export class StockAvailabilityBadgeComponent {
  readonly availableStock = input.required<number>();
  readonly requiredQuantity = input<number>(1);

  readonly isSufficient = computed(
    () => Number(this.availableStock()) >= Math.max(1, Number(this.requiredQuantity()) || 1),
  );

  readonly tooltipText = computed(() => {
    const avail = this.availableStock();
    return this.isSufficient()
      ? `Stock suficiente en sistema (${avail} u. disponibles)`
      : `Stock insuficiente en sistema (${avail} u. disponibles — permite facturar igual)`;
  });
}
