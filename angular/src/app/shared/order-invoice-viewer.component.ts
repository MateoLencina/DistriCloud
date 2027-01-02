import { CurrencyPipe, DatePipe } from '@angular/common';
import { Component, OnInit, computed, effect, inject, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import {
  ArgentineInvoiceType,
  FiscalProfile,
  TaxCondition,
  taxConditionLabel,
} from '../core/fiscal/fiscal.models';
import { SettingsApiService } from '../core/settings/settings-api.service';
import { InvoiceColumnsConfig, InvoiceDesignSettings } from '../core/settings/settings.models';
import { ArcaQrSvgComponent } from './arca-qr-svg.component';

export interface InvoiceViewerLine {
  id: string;
  product_code: string;
  product_name: string;
  quantity: number;
  unit_amount: string;
  discount_percent: string;
  vat_rate?: string;
  line_total: string;
}

export interface InvoiceViewerData {
  id: string;
  order_number: string;
  invoice_type?: ArgentineInvoiceType;
  fiscal_voucher_number?: number | null;
  cae?: string | null;
  cae_due_date?: string | null;
  arca_qr_url?: string | null;
  counterparty_name: string;
  counterparty_tax_id?: string | null;
  counterparty_tax_condition?: TaxCondition | null;
  counterparty_address?: string | null;
  counterparty_phone?: string | null;
  account_balance?: string | null;
  created_at: string;
  delivery_status: string;
  payment_status: string;
  subtotal_amount: string;
  global_discount_percent: string;
  global_discount_amount: string;
  discount_amount: string;
  net_amount?: string;
  vat_amount?: string;
  total_amount: string;
  paid_amount: string;
  remaining_amount: string;
  notes: string | null;
  lines: InvoiceViewerLine[];
}

export interface InvoiceCompanySummary {
  name: string;
  phone: string | null;
  address: string | null;
  email: string | null;
}

export interface InvoiceVisibleColumns {
  code: boolean;
  name: boolean;
  quantity: boolean;
  unitAmount: boolean;
  lineDiscount: boolean;
  vatRate: boolean;
  lineTotal: boolean;
}

function mapColumnsToVisible(cfg: InvoiceColumnsConfig): InvoiceVisibleColumns {
  return {
    code: cfg.show_code,
    name: cfg.show_description,
    quantity: cfg.show_quantity,
    unitAmount: cfg.show_unit_price,
    lineDiscount: cfg.show_discount,
    vatRate: cfg.show_vat,
    lineTotal: cfg.show_subtotal,
  };
}

@Component({
  selector: 'app-order-invoice-viewer',
  imports: [FormsModule, CurrencyPipe, DatePipe, ArcaQrSvgComponent],
  template: `
    <section class="invoice-wrapper" [class.sale-mode]="mode() === 'sale'">
      @if (!previewMode()) {
        <div class="invoice-toolbar no-print">
          <div class="col-toggles">
            <span class="toggles-title">
              Campos visibles ({{ invoices().length }} comprobante{{
                invoices().length === 1 ? '' : 's'
              }}
              • {{ paperFormatLabel() }}):
            </span>
            <label>
              <input type="checkbox" [(ngModel)]="cols.code" (change)="savePrefs()" /> ID
            </label>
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
              <input type="checkbox" [(ngModel)]="cols.vatRate" (change)="savePrefs()" /> % IVA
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
      }

      @for (inv of invoices(); track inv.id; let isLast = $last) {
        <article
          class="invoice-sheet"
          [class.page-break]="!isLast && !previewMode()"
          [class.paper-a4]="effectiveDesign().paper_format === 'A4'"
          [class.paper-a5]="effectiveDesign().paper_format === 'A5'"
          [class.paper-thermal]="effectiveDesign().paper_format === 'THERMAL_80MM'"
          [class.font-compact]="effectiveDesign().font_scale === 'COMPACT'"
          [class.font-normal]="effectiveDesign().font_scale === 'NORMAL'"
          [class.font-large]="effectiveDesign().font_scale === 'LARGE'"
          [class.borders-full]="effectiveDesign().table_border_style === 'FULL_GRID'"
          [class.borders-horizontal]="effectiveDesign().table_border_style === 'HORIZONTAL'"
          [class.borders-minimal]="effectiveDesign().table_border_style === 'MINIMAL'"
          [class.preset-modern]="effectiveDesign().template_preset === 'MODERN_BRAND'"
          [class.preset-minimal]="effectiveDesign().template_preset === 'MINIMAL_PAPER'"
          [style.--inv-accent]="effectiveDesign().accent_color"
        >
          @if (effectiveDesign().template_preset === 'MINIMAL_PAPER') {
            <header class="minimal-inv-head">
              <div class="minimal-inv-title-row">
                <h2 class="minimal-inv-title" [style.color]="effectiveDesign().accent_color">
                  {{ minimalDocumentTitle(inv) }} # {{ formatOrderNumber(inv) }}
                </h2>
                @if (
                  !previewMode() &&
                  !inv.cae &&
                  mode() === 'sale' &&
                  isFiscalVoucher(inv.invoice_type) &&
                  inv.delivery_status !== 'CANCELLED'
                ) {
                  <button
                    type="button"
                    class="btn-arca-auth no-print"
                    (click)="authorizeRequested.emit(inv.id)"
                  >
                    Autorizar CAE en ARCA
                  </button>
                }
              </div>

              <div class="minimal-inv-meta-grid">
                <div>
                  <span class="minimal-meta-label">Fecha del pedido</span>
                  <span class="minimal-meta-val">{{ inv.created_at | date: 'dd/MM/yyyy' }}</span>
                </div>
                <div>
                  <span class="minimal-meta-label">
                    {{ mode() === 'sale' ? 'Cliente' : 'Proveedor' }}
                  </span>
                  <span class="minimal-meta-val">{{ inv.counterparty_name }}</span>
                </div>
              </div>
            </header>

            <table class="inv-table minimal-inv-table">
              <thead>
                <tr>
                  @if (cols.code || cols.name) {
                    <th>Descripción</th>
                  }
                  @if (cols.quantity) {
                    <th class="num">Cantidad</th>
                  }
                  @if (cols.unitAmount) {
                    <th class="num">Precio unitario</th>
                  }
                  @if (cols.lineDiscount && hasAnyLineDiscount(inv)) {
                    <th class="num">Desc.%</th>
                  }
                  @if (cols.vatRate) {
                    <th class="num">% IVA</th>
                  }
                  @if (cols.lineTotal) {
                    <th class="num">Importe</th>
                  }
                </tr>
              </thead>
              <tbody>
                @for (line of inv.lines; track line.id) {
                  <tr>
                    @if (cols.code || cols.name) {
                      <td>{{ formatMinimalLineDescription(line) }}</td>
                    }
                    @if (cols.quantity) {
                      <td class="num">{{ line.quantity }}</td>
                    }
                    @if (cols.unitAmount) {
                      <td class="num">
                        {{ line.unit_amount | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}
                      </td>
                    }
                    @if (cols.lineDiscount && hasAnyLineDiscount(inv)) {
                      <td class="num">{{ line.discount_percent }}%</td>
                    }
                    @if (cols.vatRate) {
                      <td class="num">{{ line.vat_rate || '21.00' }}%</td>
                    }
                    @if (cols.lineTotal) {
                      <td class="num">
                        {{ line.line_total | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}
                      </td>
                    }
                  </tr>
                }
              </tbody>
            </table>

            <footer class="minimal-inv-totals">
              @if (inv.discount_amount !== '0.00') {
                <div class="minimal-tot-row">
                  <span>Subtotal</span>
                  <span>
                    {{ inv.subtotal_amount | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}
                  </span>
                </div>
                <div class="minimal-tot-row">
                  <span>Descuento</span>
                  <span>
                    -{{ inv.discount_amount | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}
                  </span>
                </div>
              }
              <div class="minimal-tot-row minimal-grand-total">
                <strong>Total</strong>
                <strong>{{ inv.total_amount | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}</strong>
              </div>
            </footer>

            @if (inv.cae) {
              <div class="arca-cae-footer">
                <div class="arca-qr-block">
                  @if (inv.arca_qr_url) {
                    <app-arca-qr-svg [url]="inv.arca_qr_url" />
                  }
                  <div class="arca-brand-text">
                    <strong>Comprobante Autorizado — ARCA</strong>
                    <span>Código QR Fiscal Oficial (RG 4892/2020)</span>
                  </div>
                </div>
                <div class="arca-cae-meta">
                  <div><strong>CAE N°:</strong> {{ inv.cae }}</div>
                  @if (inv.cae_due_date) {
                    <div>
                      <strong>Fecha Vto. CAE:</strong> {{ inv.cae_due_date | date: 'dd/MM/yyyy' }}
                    </div>
                  }
                </div>
              </div>
            }
          } @else {
          @if (effectiveDesign().template_preset === 'MODERN_BRAND') {
            <div class="modern-brand-banner">
              <div style="display: flex; align-items: center; gap: 0.75rem">
                @if (effectiveDesign().logo_data_url; as logoUrl) {
                  <img
                    [src]="logoUrl"
                    alt="Logo del negocio"
                    class="inv-logo-img"
                    [class.logo-small]="effectiveDesign().logo_size === 'SMALL'"
                    [class.logo-medium]="effectiveDesign().logo_size === 'MEDIUM'"
                    [class.logo-large]="effectiveDesign().logo_size === 'LARGE'"
                    style="background: #fff; padding: 3px 6px; border-radius: 6px"
                  />
                }
                <div>
                  <strong style="font-size: 1.05rem; display: block">
                    {{ issuerDisplayName() }}
                  </strong>
                  @if (companySummaryLine()) {
                    <span style="font-size: 0.78rem; opacity: 0.9">{{ companySummaryLine() }}</span>
                  }
                </div>
              </div>
              <div style="text-align: right; font-size: 0.82rem">
                <strong>{{ voucherHeading(inv.invoice_type) }}</strong>
                <div>N° {{ formatOrderNumber(inv) }}</div>
              </div>
            </div>
          } @else {
            <div
              class="inv-brand-block"
              [class.align-center]="
                effectiveDesign().header_alignment === 'CENTER' ||
                effectiveDesign().paper_format === 'THERMAL_80MM'
              "
              [class.align-right]="effectiveDesign().header_alignment === 'RIGHT'"
            >
              @if (effectiveDesign().logo_data_url; as logoUrl) {
                <img
                  [src]="logoUrl"
                  alt="Logo del negocio"
                  class="inv-logo-img"
                  [class.logo-small]="effectiveDesign().logo_size === 'SMALL'"
                  [class.logo-medium]="effectiveDesign().logo_size === 'MEDIUM'"
                  [class.logo-large]="effectiveDesign().logo_size === 'LARGE'"
                />
              }
              <div>
                <div class="issuer-name">{{ issuerDisplayName() }}</div>
                @if (companySummaryLine()) {
                  <div class="inv-note">{{ companySummaryLine() }}</div>
                }
              </div>
            </div>
          }

          <header class="inv-header">
            <div class="inv-party">
              @if (effectiveDesign().template_preset !== 'MODERN_BRAND') {
                <span class="inv-type">
                  {{ voucherHeading(inv.invoice_type) }}
                </span>
              }
              @if (isFiscalVoucher(inv.invoice_type) && fiscalProfile(); as fp) {
                <div class="inv-note">
                  @if (fp.cuit) {
                    <span>CUIT Emisor: {{ fp.cuit }} | </span>
                  }
                  <span>{{ formatTaxCond(fp.tax_condition) }}</span>
                  @if (fp.gross_income_number) {
                    <span> | IIBB: {{ fp.gross_income_number }}</span>
                  }
                </div>
                @if (fp.fiscal_address) {
                  <div class="inv-note">{{ fp.fiscal_address }}</div>
                }
              }

              <h3>{{ mode() === 'sale' ? 'Cliente:' : 'Proveedor:' }} {{ inv.counterparty_name }}</h3>

              @if (effectiveDesign().show_party_details) {
                @if (inv.counterparty_tax_id || inv.counterparty_tax_condition) {
                  <p class="inv-note">
                    @if (inv.counterparty_tax_id) {
                      <strong>CUIT/CUIL/DNI:</strong> {{ inv.counterparty_tax_id }}
                    }
                    @if (inv.counterparty_tax_condition) {
                      <span> — {{ formatTaxCond(inv.counterparty_tax_condition) }}</span>
                    }
                  </p>
                }
                @if (inv.counterparty_address || inv.counterparty_phone) {
                  <p class="inv-note">
                    @if (inv.counterparty_address) {
                      <span>{{ inv.counterparty_address }}</span>
                    }
                    @if (inv.counterparty_address && inv.counterparty_phone) {
                      <span> • </span>
                    }
                    @if (inv.counterparty_phone) {
                      <span>Tel: {{ inv.counterparty_phone }}</span>
                    }
                  </p>
                }
              }

              @if (effectiveDesign().show_notes && inv.notes) {
                <p class="inv-note">Nota: {{ inv.notes }}</p>
              }
            </div>

            <div class="letter-badge">
              <span class="letter-char">{{ voucherLetter(inv.invoice_type) }}</span>
              <small class="letter-code">{{ voucherCodeLabel(inv.invoice_type) }}</small>
            </div>

            <div class="inv-meta">
              <div><strong>Comprobante:</strong> {{ formatOrderNumber(inv) }}</div>
              <div><strong>Fecha:</strong> {{ inv.created_at | date: 'dd/MM/yyyy HH:mm' }}</div>
              @if (inv.cae) {
                <div><strong>CAE N°:</strong> {{ inv.cae }}</div>
              } @else if (
                !previewMode() &&
                mode() === 'sale' &&
                isFiscalVoucher(inv.invoice_type) &&
                inv.delivery_status !== 'CANCELLED'
              ) {
                <div class="no-print" style="margin-top: 0.35rem">
                  <button
                    type="button"
                    class="btn-arca-auth"
                    (click)="authorizeRequested.emit(inv.id)"
                  >
                    Autorizar CAE en ARCA
                  </button>
                </div>
              }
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
                    {{
                      effectiveDesign().paper_format === 'THERMAL_80MM'
                        ? 'Cant.'
                        : mode() === 'sale'
                          ? 'Cantidad Vendida'
                          : 'Cantidad Comprada'
                    }}
                  </th>
                }
                @if (cols.unitAmount) {
                  <th class="num">
                    {{
                      effectiveDesign().paper_format === 'THERMAL_80MM'
                        ? 'P. Unit.'
                        : mode() === 'sale'
                          ? 'Precio Venta'
                          : 'Precio Costo'
                    }}
                  </th>
                }
                @if (cols.lineDiscount) {
                  <th class="num">% Dto.</th>
                }
                @if (cols.vatRate) {
                  <th class="num">% IVA</th>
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
                  @if (cols.vatRate) {
                    <td class="num">{{ line.vat_rate || '21.00' }}%</td>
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
              <strong>
                {{ inv.subtotal_amount | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}
              </strong>
            </div>
            @if (inv.discount_amount !== '0.00') {
              <div class="disc-line">
                Descuento global ({{ inv.global_discount_percent }}% +
                {{ inv.global_discount_amount | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}):
                <strong>
                  -{{ inv.discount_amount | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}
                </strong>
              </div>
            }

            @if (inv.invoice_type === 'FACTURA_A') {
              <div>
                Importe Neto Gravado:
                <strong>
                  {{
                    (inv.net_amount || inv.total_amount)
                      | currency: 'ARS' : 'symbol-narrow' : '1.2-2'
                  }}
                </strong>
              </div>
              <div>
                IVA Discriminado:
                <strong>
                  {{ (inv.vat_amount || '0.00') | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}
                </strong>
              </div>
            }

            <div class="grand-total" [style.color]="effectiveDesign().accent_color">
              Total Comprobante:
              <strong>{{ inv.total_amount | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}</strong>
            </div>

            @if (inv.invoice_type === 'FACTURA_B' && inv.vat_amount && inv.vat_amount !== '0.00') {
              <div class="payment-summary">
                Régimen de Transparencia Fiscal (Ley 27.743) — IVA Contenido:
                <strong>
                  {{ inv.vat_amount | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}
                </strong>
              </div>
            }

            @if (inv.invoice_type === 'FACTURA_C') {
              <div class="payment-summary">
                Responsable Monotributo — El importe total no discrimina IVA.
              </div>
            }

            @if (effectiveDesign().show_account_balance) {
              <div class="payment-summary">
                Abonado: {{ inv.paid_amount | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }} | Saldo
                comprobante:
                <strong>
                  {{ inv.remaining_amount | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}
                </strong>
                @if (mode() === 'sale' && inv.account_balance) {
                  <span>
                    | Saldo Cta. Cte. Cliente:
                    <strong>
                      {{ inv.account_balance | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}
                    </strong>
                  </span>
                }
              </div>
            }
          </footer>

          @if (
            (effectiveDesign().show_payment_details && effectiveDesign().payment_details_text) ||
            effectiveDesign().show_signature_box
          ) {
            <div class="inv-extra-blocks">
              @if (
                effectiveDesign().show_payment_details &&
                effectiveDesign().payment_details_text;
                as payInfo
              ) {
                <div class="inv-payment-box">
                  <strong style="display: block; margin-bottom: 0.2rem">
                    Datos de Pago / Transferencia:
                  </strong>
                  <span>{{ payInfo }}</span>
                </div>
              }
              @if (effectiveDesign().show_signature_box) {
                <div class="inv-signature-box">Firma y Aclaración — Recibí conforme</div>
              }
            </div>
          }

          @if (inv.cae) {
            <div class="arca-cae-footer">
              <div class="arca-qr-block">
                @if (inv.arca_qr_url) {
                  <app-arca-qr-svg [url]="inv.arca_qr_url" />
                }
                <div class="arca-brand-text">
                  <strong>Comprobante Autorizado — ARCA</strong>
                  <span>Código QR Fiscal Oficial (RG 4892/2020)</span>
                  <span>Agencia de Recaudación y Control Aduanero</span>
                </div>
              </div>
              <div class="arca-cae-meta">
                <div><strong>CAE N°:</strong> {{ inv.cae }}</div>
                @if (inv.cae_due_date) {
                  <div>
                    <strong>Fecha Vto. CAE:</strong> {{ inv.cae_due_date | date: 'dd/MM/yyyy' }}
                  </div>
                }
              </div>
            </div>
          }

          @if (
            effectiveDesign().show_footer_legend &&
            effectiveDesign().footer_legend_text;
            as footerTxt
          ) {
            <div class="inv-footer-legend">{{ footerTxt }}</div>
          }
          }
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

    .inv-header {
      display: grid;
      grid-template-columns: 1fr auto 1fr;
      align-items: start;
      gap: 0.85rem;
    }

    .inv-meta {
      text-align: right;
      font-size: 0.84em;
      color: #475569;
    }

    .letter-badge {
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      min-width: 52px;
      padding: 0.28rem 0.5rem;
      border: 2px solid #0f172a;
      border-radius: 8px;
      background: #f8fafc;
      color: #0f172a;
    }

    .letter-char {
      font-size: 1.38rem;
      font-weight: 800;
      line-height: 1.1;
    }

    .letter-code {
      font-size: 0.62rem;
      font-weight: 700;
      color: #475569;
    }

    .issuer-name {
      font-weight: 700;
      font-size: 1.02em;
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
      font-size: 0.75em;
      font-weight: 700;
      letter-spacing: 0.04em;
      color: #475569;
    }

    .inv-header h3 {
      margin: 0.25rem 0 0.15rem;
      font-size: 1.06em;
    }

    .inv-note {
      margin: 0.1rem 0;
      font-size: 0.84em;
      color: #475569;
    }

    .inv-table {
      width: 100%;
      border-collapse: collapse;
      margin: 0.9rem 0;
      font-size: 0.94em;
    }

    .inv-table th,
    .inv-table td {
      padding: 0.5rem 0.45rem;
      text-align: left;
    }

    .inv-table .num {
      text-align: right;
    }

    .inv-totals {
      display: flex;
      flex-direction: column;
      align-items: flex-end;
      gap: 0.26rem;
      font-size: 0.95em;
    }

    .disc-line {
      color: #059669;
    }

    .grand-total {
      font-size: 1.14em;
      font-weight: 700;
    }

    .payment-summary {
      font-size: 0.84em;
      color: #475569;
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
      background: var(--dc-surface);
      color: var(--dc-text);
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
  private readonly settingsApi = inject(SettingsApiService);

  readonly mode = input.required<'sale' | 'purchase'>();
  readonly invoices = input.required<InvoiceViewerData[]>();
  readonly fiscalProfile = input<FiscalProfile | null>(null);
  readonly previewMode = input<boolean>(false);
  readonly designOverride = input<InvoiceDesignSettings | null>(null);
  readonly companyOverride = input<InvoiceCompanySummary | null>(null);
  readonly closed = output<void>();
  readonly authorizeRequested = output<string>();

  readonly ready = signal(false);

  readonly effectiveDesign = computed<InvoiceDesignSettings>(
    () => this.designOverride() ?? this.settingsApi.invoiceDesign(),
  );

  readonly issuerDisplayName = computed(() => {
    const fp = this.fiscalProfile();
    if (fp?.business_name) {
      return fp.business_name;
    }
    const comp = this.companyOverride();
    if (comp?.name) {
      return comp.name;
    }
    return this.settingsApi.companyName();
  });

  readonly companySummaryLine = computed(() => {
    const comp = this.companyOverride();
    const cached = this.settingsApi.cachedSettings();
    const addr = comp ? comp.address : cached?.company_address;
    const phone = comp ? comp.phone : cached?.company_phone;
    const email = comp ? comp.email : cached?.company_email;
    return [addr, phone ? `Tel: ${phone}` : null, email].filter(Boolean).join(' • ');
  });

  readonly paperFormatLabel = computed(() => {
    const fmt = this.effectiveDesign().paper_format;
    if (fmt === 'A5') return 'Media hoja A5';
    if (fmt === 'THERMAL_80MM') return 'Ticket 80mm';
    return 'Hoja A4';
  });

  cols: InvoiceVisibleColumns = {
    code: true,
    name: true,
    quantity: true,
    unitAmount: true,
    lineDiscount: true,
    vatRate: false,
    lineTotal: true,
  };

  constructor() {
    effect(() => {
      const design = this.effectiveDesign();
      const targetCols = this.mode() === 'sale' ? design.sale_columns : design.purchase_columns;
      if (this.previewMode()) {
        this.cols = mapColumnsToVisible(targetCols);
      }
    });
  }

  ngOnInit(): void {
    const design = this.effectiveDesign();
    const defaultCols = mapColumnsToVisible(
      this.mode() === 'sale' ? design.sale_columns : design.purchase_columns,
    );
    this.cols = { ...defaultCols };

    if (!this.previewMode()) {
      const raw = localStorage.getItem(this.storageKey());
      if (raw) {
        try {
          this.cols = { ...this.cols, ...(JSON.parse(raw) as Partial<InvoiceVisibleColumns>) };
        } catch {
          // Ignorar preferencias corruptas
        }
      }
    }
    this.ready.set(true);
  }

  savePrefs(): void {
    if (!this.previewMode()) {
      localStorage.setItem(this.storageKey(), JSON.stringify(this.cols));
    }
  }

  printInvoice(): void {
    window.print();
  }

  isFiscalVoucher(type?: ArgentineInvoiceType): boolean {
    return Boolean(type && type !== 'X');
  }

  voucherLetter(type?: ArgentineInvoiceType): string {
    if (type === 'FACTURA_A') return 'A';
    if (type === 'FACTURA_B') return 'B';
    if (type === 'FACTURA_C') return 'C';
    return 'X';
  }

  voucherCodeLabel(type?: ArgentineInvoiceType): string {
    if (type === 'FACTURA_A') return 'COD. 001';
    if (type === 'FACTURA_B') return 'COD. 006';
    if (type === 'FACTURA_C') return 'COD. 011';
    return 'NO FISCAL';
  }

  voucherHeading(type?: ArgentineInvoiceType): string {
    if (this.mode() === 'purchase') {
      if (type && type !== 'X') {
        return `COMPROBANTE DE COMPRA (${this.voucherLetter(type)})`;
      }
      return 'FACTURA / PEDIDO DE COMPRA';
    }
    if (type === 'FACTURA_A') return 'FACTURA A — ORIGINAL';
    if (type === 'FACTURA_B') return 'FACTURA B — ORIGINAL';
    if (type === 'FACTURA_C') return 'FACTURA C — ORIGINAL';
    return 'FACTURA / REMITO DE VENTA';
  }

  formatOrderNumber(inv: InvoiceViewerData): string {
    const fp = this.fiscalProfile();
    if (inv.fiscal_voucher_number) {
      const pos = String(fp?.point_of_sale ?? 1).padStart(5, '0');
      const cbte = String(inv.fiscal_voucher_number).padStart(8, '0');
      return `${pos}-${cbte}`;
    }
    if (this.isFiscalVoucher(inv.invoice_type) && fp) {
      const pos = String(fp.point_of_sale).padStart(5, '0');
      return `${pos}-${inv.order_number}`;
    }
    return inv.order_number;
  }

  formatTaxCond(cond?: TaxCondition | null): string {
    return taxConditionLabel(cond);
  }

  minimalDocumentTitle(inv: InvoiceViewerData): string {
    if (this.mode() === 'purchase') {
      return 'Pedido de Compra';
    }
    if (inv.delivery_status === 'DRAFT') {
      return 'Presupuesto';
    }
    return 'Pedido';
  }

  formatMinimalLineDescription(line: InvoiceViewerLine): string {
    const isPromo = line.product_code === 'PROMO';
    if (this.cols.code && this.cols.name) {
      if (isPromo || !line.product_code) {
        return line.product_name;
      }
      return `[${line.product_code}] ${line.product_name}`;
    }
    if (this.cols.code) {
      return line.product_code;
    }
    return line.product_name;
  }

  hasAnyLineDiscount(inv: InvoiceViewerData): boolean {
    return inv.lines.some((l) => (Number(l.discount_percent) || 0) > 0);
  }

  private storageKey(): string {
    return `districloud_invoice_cols_${this.mode()}`;
  }
}
