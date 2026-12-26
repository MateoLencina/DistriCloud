import { CurrencyPipe, DatePipe } from '@angular/common';
import { Component, OnInit, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';

export interface InvoiceViewerLine {
  id: string;
  product_code: string;
  product_name: string;
  quantity: number;
  unit_amount: string;
  discount_percent: string;
  line_total: string;
}

export interface InvoiceViewerData {
  id: string;
  order_number: string;
  counterparty_name: string;
  created_at: string;
  delivery_status: string;
  payment_status: string;
  subtotal_amount: string;
  global_discount_percent: string;
  global_discount_amount: string;
  discount_amount: string;
  total_amount: string;
  paid_amount: string;
  remaining_amount: string;
  notes: string | null;
  lines: InvoiceViewerLine[];
}

export interface InvoiceVisibleColumns {
  code: boolean;
  name: boolean;
  quantity: boolean;
  unitAmount: boolean;
  lineDiscount: boolean;
  lineTotal: boolean;
}

@Component({
  selector: 'app-order-invoice-viewer',
  imports: [FormsModule, CurrencyPipe, DatePipe],
  template: `
    <section class="invoice-wrapper" [class.sale-mode]="mode() === 'sale'">
      <div class="invoice-toolbar no-print">
        <div class="col-toggles">
          <span class="toggles-title">
            Campos visibles ({{ invoices().length }} comprobante{{
              invoices().length === 1 ? '' : 's'
            }}):
          </span>
          <label><input type="checkbox" [(ngModel)]="cols.code" (change)="savePrefs()" /> ID</label>
          <label>
            <input type="checkbox" [(ngModel)]="cols.name" (change)="savePrefs()" /> Nombre
          </label>
          <label>
            <input type="checkbox" [(ngModel)]="cols.quantity" (change)="savePrefs()" />
            {{ mode() === 'sale' ? 'Cant. vendida' : 'Cant. comprada' }}
          </label>
          <label>
            <input type="checkbox" [(ngModel)]="cols.unitAmount" (change)="savePrefs()" />
            {{ mode() === 'sale' ? 'Precio venta' : 'Precio costo' }}
          </label>
          <label>
            <input type="checkbox" [(ngModel)]="cols.lineDiscount" (change)="savePrefs()" /> % Dto.
          </label>
          <label>
            <input type="checkbox" [(ngModel)]="cols.lineTotal" (change)="savePrefs()" /> Subtotal
          </label>
        </div>

        <div class="toolbar-actions">
          <button type="button" class="btn-print" (click)="printInvoice()">
            Imprimir / PDF ({{ invoices().length }})
          </button>
          <button type="button" class="btn-close" (click)="closed.emit()">Cerrar</button>
        </div>
      </div>

      @for (inv of invoices(); track inv.id; let isLast = $last) {
        <article class="invoice-sheet" [class.page-break]="!isLast">
          <header class="inv-header">
            <div>
              <span class="inv-type">
                {{ mode() === 'sale' ? 'FACTURA / REMITO DE VENTA' : 'FACTURA DE COMPRA' }}
              </span>
              <h3>{{ mode() === 'sale' ? 'Cliente:' : 'Proveedor:' }} {{ inv.counterparty_name }}</h3>
              @if (inv.notes) {
                <p class="inv-note">Nota: {{ inv.notes }}</p>
              }
            </div>
            <div class="inv-meta">
              <div><strong>Pedido:</strong> {{ inv.order_number }}</div>
              <div><strong>Fecha:</strong> {{ inv.created_at | date: 'dd/MM/yyyy HH:mm' }}</div>
            </div>
          </header>

          <table class="inv-table">
            <thead>
              <tr>
                @if (cols.code) {
                  <th>ID</th>
                }
                @if (cols.name) {
                  <th>Producto</th>
                }
                @if (cols.quantity) {
                  <th class="num">
                    {{ mode() === 'sale' ? 'Cantidad Vendida' : 'Cantidad Comprada' }}
                  </th>
                }
                @if (cols.unitAmount) {
                  <th class="num">
                    {{ mode() === 'sale' ? 'Precio Venta' : 'Precio Costo' }}
                  </th>
                }
                @if (cols.lineDiscount) {
                  <th class="num">% Dto.</th>
                }
                @if (cols.lineTotal) {
                  <th class="num">Subtotal</th>
                }
              </tr>
            </thead>
            <tbody>
              @for (line of inv.lines; track line.id) {
                <tr>
                  @if (cols.code) {
                    <td><code>{{ line.product_code }}</code></td>
                  }
                  @if (cols.name) {
                    <td>{{ line.product_name }}</td>
                  }
                  @if (cols.quantity) {
                    <td class="num">{{ line.quantity }}</td>
                  }
                  @if (cols.unitAmount) {
                    <td class="num">
                      {{ line.unit_amount | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}
                    </td>
                  }
                  @if (cols.lineDiscount) {
                    <td class="num">{{ line.discount_percent }}%</td>
                  }
                  @if (cols.lineTotal) {
                    <td class="num strong">
                      {{ line.line_total | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}
                    </td>
                  }
                </tr>
              }
            </tbody>
          </table>

          <footer class="inv-totals">
            <div>
              Subtotal líneas:
              <strong>{{ inv.subtotal_amount | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}</strong>
            </div>
            @if (inv.discount_amount !== '0.00') {
              <div class="disc-line">
                Descuento global ({{ inv.global_discount_percent }}% +
                {{ inv.global_discount_amount | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}):
                <strong>-{{ inv.discount_amount | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}</strong>
              </div>
            }
            <div class="grand-total">
              Total Factura:
              <strong>{{ inv.total_amount | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}</strong>
            </div>
            <div class="payment-summary">
              Abonado: {{ inv.paid_amount | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }} | Saldo
              pendiente:
              <strong>{{ inv.remaining_amount | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}</strong>
            </div>
          </footer>
        </article>
      }
    </section>
  `,
  styles: `
    .invoice-wrapper {
      display: flex;
      flex-direction: column;
      gap: 1rem;
    }

    .invoice-toolbar {
      background: var(--dc-surface);
      border: 1px solid var(--dc-border);
      border-radius: 10px;
      padding: 0.9rem 1.15rem;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 1rem;
      flex-wrap: wrap;
    }

    .invoice-sheet {
      background: var(--dc-surface);
      border: 1px solid var(--dc-border);
      border-top: 4px solid var(--dc-purchase);
      border-radius: 10px;
      padding: 1.25rem;
    }

    .sale-mode .invoice-sheet {
      border-top-color: var(--dc-sale);
    }

    .inv-header {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 1rem;
      flex-wrap: wrap;
    }

    .col-toggles,
    .toolbar-actions {
      display: flex;
      align-items: center;
      gap: 0.65rem;
      flex-wrap: wrap;
      font-size: 0.83rem;
    }

    .toggles-title {
      font-weight: 700;
      color: var(--dc-muted);
    }

    .col-toggles label {
      display: inline-flex;
      align-items: center;
      gap: 0.25rem;
      cursor: pointer;
    }

    .inv-type {
      font-size: 0.74rem;
      font-weight: 700;
      letter-spacing: 0.04em;
      color: var(--dc-muted);
    }

    .inv-header h3 {
      margin: 0.2rem 0;
      font-size: 1.15rem;
    }

    .inv-note,
    .inv-meta {
      margin: 0;
      font-size: 0.85rem;
      color: var(--dc-muted);
    }

    .inv-table {
      width: 100%;
      border-collapse: collapse;
      margin: 1rem 0;
      font-size: 0.88rem;
    }

    .inv-table th,
    .inv-table td {
      padding: 0.55rem 0.5rem;
      border-bottom: 1px solid var(--dc-border);
      text-align: left;
    }

    .inv-table .num {
      text-align: right;
    }

    .inv-totals {
      display: flex;
      flex-direction: column;
      align-items: flex-end;
      gap: 0.3rem;
      font-size: 0.9rem;
    }

    .disc-line {
      color: #059669;
    }

    .grand-total {
      font-size: 1.12rem;
    }

    .payment-summary {
      font-size: 0.83rem;
      color: var(--dc-muted);
    }

    .strong {
      font-weight: 600;
    }

    .btn-print,
    .btn-close {
      padding: 0.38rem 0.75rem;
      border-radius: 6px;
      font-size: 0.82rem;
      font-weight: 600;
      cursor: pointer;
      border: 1px solid var(--dc-border);
      background: #fff;
    }

    .btn-print {
      background: var(--dc-topbar-bg);
      color: #fff;
      border-color: var(--dc-topbar-bg);
    }

    @media print {
      .invoice-sheet {
        border: 1px solid #cbd5e1;
        border-radius: 0;
        box-shadow: none;
      }

      .invoice-sheet.page-break {
        break-after: page;
        page-break-after: always;
      }
    }
  `,
})
export class OrderInvoiceViewerComponent implements OnInit {
  readonly mode = input.required<'sale' | 'purchase'>();
  readonly invoices = input.required<InvoiceViewerData[]>();
  readonly closed = output<void>();

  readonly ready = signal(false);

  cols: InvoiceVisibleColumns = {
    code: true,
    name: true,
    quantity: true,
    unitAmount: true,
    lineDiscount: true,
    lineTotal: true,
  };

  ngOnInit(): void {
    const raw = localStorage.getItem(this.storageKey());
    if (raw) {
      try {
        this.cols = { ...this.cols, ...(JSON.parse(raw) as Partial<InvoiceVisibleColumns>) };
      } catch {
        // Ignorar preferencias corruptas
      }
    }
    this.ready.set(true);
  }

  savePrefs(): void {
    localStorage.setItem(this.storageKey(), JSON.stringify(this.cols));
  }

  printInvoice(): void {
    window.print();
  }

  private storageKey(): string {
    return `districloud_invoice_cols_${this.mode()}`;
  }
}
