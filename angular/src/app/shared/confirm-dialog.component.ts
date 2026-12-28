import { Component, HostListener, input, output } from '@angular/core';

export interface ConfirmDialogState {
  title: string;
  message: string;
  confirmLabel?: string;
  cancelLabel?: string;
  onConfirm: () => void;
}

@Component({
  selector: 'app-confirm-dialog',
  template: `
    <div class="confirm-backdrop no-print" (click)="onBackdropClick($event)">
      <div
        class="confirm-modal"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="confirm-dialog-title"
        aria-describedby="confirm-dialog-desc"
      >
        <h3 id="confirm-dialog-title">{{ title() }}</h3>
        <p id="confirm-dialog-desc">{{ message() }}</p>

        <div class="confirm-actions">
          <button
            type="button"
            class="btn-cancel-dlg"
            [disabled]="busy()"
            (click)="cancelled.emit()"
          >
            {{ cancelLabel() }}
          </button>
          <button
            type="button"
            class="btn-confirm-dlg"
            [disabled]="busy()"
            (click)="confirmed.emit()"
          >
            {{ confirmLabel() }}
          </button>
        </div>
      </div>
    </div>
  `,
  styles: `
    .confirm-backdrop {
      position: fixed;
      inset: 0;
      z-index: 1200;
      background: rgba(15, 23, 42, 0.45);
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 1rem;
    }

    .confirm-modal {
      width: 100%;
      max-width: 430px;
      background: var(--dc-surface);
      border: 1px solid var(--dc-border);
      border-top: 4px solid #dc2626;
      border-radius: 12px;
      padding: 1.3rem 1.4rem;
      box-shadow: 0 20px 35px -10px rgba(15, 23, 42, 0.28);
    }

    .confirm-modal h3 {
      margin: 0 0 0.5rem;
      font-size: 1.08rem;
      color: var(--dc-text);
    }

    .confirm-modal p {
      margin: 0 0 1.2rem;
      font-size: 0.92rem;
      line-height: 1.45;
      color: var(--dc-muted);
    }

    .confirm-actions {
      display: flex;
      justify-content: flex-end;
      gap: 0.6rem;
    }

    .btn-cancel-dlg,
    .btn-confirm-dlg {
      padding: 0.5rem 1rem;
      border-radius: 7px;
      font-size: 0.88rem;
      font-weight: 600;
      cursor: pointer;
    }

    .btn-cancel-dlg {
      background: #ffffff;
      border: 1px solid var(--dc-border);
      color: var(--dc-text);
    }

    .btn-confirm-dlg {
      background: #dc2626;
      border: 1px solid #dc2626;
      color: #ffffff;
    }

    .btn-cancel-dlg:disabled,
    .btn-confirm-dlg:disabled {
      opacity: 0.55;
      cursor: not-allowed;
    }
  `,
})
export class ConfirmDialogComponent {
  readonly title = input<string>('Confirmar eliminación');
  readonly message = input<string>('¿Estás seguro de que querés eliminar este registro?');
  readonly confirmLabel = input<string>('Sí, eliminar');
  readonly cancelLabel = input<string>('No');
  readonly busy = input<boolean>(false);

  readonly confirmed = output<void>();
  readonly cancelled = output<void>();

  @HostListener('document:keydown.escape')
  onEscapeKey(): void {
    if (!this.busy()) {
      this.cancelled.emit();
    }
  }

  onBackdropClick(event: MouseEvent): void {
    if (event.target === event.currentTarget && !this.busy()) {
      this.cancelled.emit();
    }
  }
}
