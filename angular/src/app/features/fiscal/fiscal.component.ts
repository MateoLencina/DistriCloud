import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { FiscalApiService } from '../../core/fiscal/fiscal-api.service';
import { TaxCondition } from '../../core/fiscal/fiscal.models';

@Component({
  selector: 'app-fiscal',
  imports: [FormsModule],
  template: `
    <div class="fiscal-page">
      <header class="action-bar">
        <div>
          <span class="module-tag">Configuración Legal Argentina (100% Opcional)</span>
          <h1>Datos Fiscales e Impuestos (ARCA / IVA)</h1>
          <p class="subtitle">
            Podés usar DistriCloud sin activar este módulo (modo ágil con Comprobante X), o
            activarlo cuando tu negocio requiera CUIT, IVA y Facturas A, B o C.
          </p>
        </div>
      </header>

      @if (feedback(); as msg) {
        <div class="feedback-banner" [class.error]="msg.isError" role="status">
          <span>{{ msg.text }}</span>
          <button type="button" class="btn-link" (click)="feedback.set(null)">✕</button>
        </div>
      }

      <section class="panel-card">
        <label class="switch-banner">
          <input type="checkbox" [(ngModel)]="isFiscalEnabled" />
          <div>
            <strong>Activar datos fiscales e impuestos en comprobantes</strong>
            <span class="switch-desc">
              @if (isFiscalEnabled) {
                Activo: los nuevos Pedidos de Venta determinarán automáticamente Factura A, B o C
                según tu condición frente al IVA y la del cliente.
              } @else {
                Desactivado (Modo Ágil): no se exige ningún dato fiscal y todos los pedidos se
                emiten como Comprobante / Remito X.
              }
            </span>
          </div>
        </label>

        <form class="fiscal-grid" (ngSubmit)="onSave()">
          <div class="field">
            <label for="f_bname">Razón Social / Nombre Comercial</label>
            <input
              id="f_bname"
              type="text"
              [(ngModel)]="businessName"
              name="businessName"
              placeholder="Ej. Distribuidora Centro SRL"
            />
          </div>

          <div class="field">
            <label for="f_cuit">CUIT del Emisor (11 dígitos, valida Módulo 11)</label>
            <input
              id="f_cuit"
              type="text"
              [(ngModel)]="cuit"
              name="cuit"
              placeholder="Ej. 20-12345678-6"
            />
          </div>

          <div class="field">
            <label for="f_cond">Condición frente al IVA del Negocio</label>
            <select id="f_cond" [(ngModel)]="taxCondition" name="taxCondition">
              <option value="MONOTRIBUTO">Responsable Monotributo (Emite Factura C)</option>
              <option value="RESPONSABLE_INSCRIPTO">
                IVA Responsable Inscripto (Emite Factura A o B)
              </option>
              <option value="EXENTO">IVA Sujeto Exento (Emite Factura C)</option>
            </select>
          </div>

          <div class="field">
            <label for="f_pos">Punto de Venta (ej. 1 → 00001)</label>
            <input
              id="f_pos"
              type="number"
              min="1"
              max="99999"
              [(ngModel)]="pointOfSale"
              name="pointOfSale"
            />
          </div>

          <div class="field">
            <label for="f_iibb">Ingresos Brutos (IIBB / Convenio)</label>
            <input
              id="f_iibb"
              type="text"
              [(ngModel)]="grossIncomeNumber"
              name="grossIncomeNumber"
              placeholder="Ej. Exento o N° inscripción"
            />
          </div>

          <div class="field">
            <label for="f_start">Inicio de Actividades</label>
            <input
              id="f_start"
              type="date"
              [(ngModel)]="activityStartDate"
              name="activityStartDate"
            />
          </div>

          <div class="field full-span">
            <label for="f_addr">Domicilio Comercial</label>
            <input
              id="f_addr"
              type="text"
              [(ngModel)]="fiscalAddress"
              name="fiscalAddress"
              placeholder="Ej. Av. San Martín 1250, Concepción del Uruguay, Entre Ríos"
            />
          </div>

          <div class="full-span actions-end">
            <button type="submit" class="btn-primary" [disabled]="isSaving()">
              {{ isSaving() ? 'Guardando...' : 'Guardar Configuración Fiscal' }}
            </button>
          </div>
        </form>
      </section>

      <section class="panel-card guide-card">
        <h2>Guía rápida de normativa argentina aplicada automáticamente</h2>
        <ul>
          <li>
            <strong>Modo Desactivado (por defecto):</strong> emite <strong>Comprobante X</strong>
            sin requerir CUIT ni IVA en clientes, proveedores ni productos.
          </li>
          <li>
            <strong>Negocio Monotributista:</strong> emite automáticamente
            <strong>Factura C</strong> a cualquier cliente (sin discriminar IVA).
          </li>
          <li>
            <strong>Negocio Responsable Inscripto:</strong> emite <strong>Factura A</strong> (con
            Neto Gravado + IVA discriminado) cuando el cliente es Responsable Inscripto o
            Monotributista, y <strong>Factura B</strong> (informando el <em>IVA Contenido</em> por
            Ley 27.743 de Transparencia Fiscal) cuando el cliente es Consumidor Final o Exento.
          </li>
        </ul>
      </section>
    </div>
  `,
  styles: `
    .fiscal-page {
      display: flex;
      flex-direction: column;
      gap: 1.2rem;
    }

    .module-tag {
      font-size: 0.74rem;
      font-weight: 700;
      text-transform: uppercase;
      color: var(--dc-accent);
    }

    h1 {
      margin: 0.15rem 0;
      font-size: 1.4rem;
    }

    h2 {
      margin: 0 0 0.6rem;
      font-size: 1.05rem;
    }

    .subtitle {
      margin: 0;
      color: var(--dc-muted);
      font-size: 0.9rem;
    }

    .panel-card {
      background: var(--dc-surface);
      border: 1px solid var(--dc-border);
      border-radius: 10px;
      padding: 1.25rem;
    }

    .switch-banner {
      display: flex;
      align-items: flex-start;
      gap: 0.75rem;
      padding: 0.9rem 1rem;
      border-radius: 9px;
      background: #f8fafc;
      border: 1px solid var(--dc-border);
      cursor: pointer;
    }

    .switch-banner input {
      width: 18px;
      height: 18px;
      margin-top: 0.15rem;
      accent-color: var(--dc-topbar-bg);
    }

    .switch-desc {
      display: block;
      font-size: 0.84rem;
      color: var(--dc-muted);
      margin-top: 0.2rem;
    }

    .fiscal-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
      gap: 0.95rem;
      margin-top: 1.1rem;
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

    .full-span {
      grid-column: 1 / -1;
    }

    input,
    select {
      padding: 0.52rem 0.7rem;
      border: 1px solid var(--dc-border);
      border-radius: 7px;
      font-size: 0.89rem;
    }

    .actions-end {
      display: flex;
      justify-content: flex-end;
    }

    .btn-primary {
      padding: 0.55rem 1.05rem;
      border-radius: 7px;
      font-weight: 600;
      font-size: 0.88rem;
      cursor: pointer;
      border: none;
      background: var(--dc-topbar-bg);
      color: #fff;
    }

    .guide-card ul {
      margin: 0;
      padding-left: 1.2rem;
      line-height: 1.6;
      font-size: 0.88rem;
      color: var(--dc-text);
    }

    .feedback-banner {
      display: flex;
      justify-content: space-between;
      padding: 0.7rem 1rem;
      border-radius: 8px;
      background: #ecfdf5;
      color: #065f46;
      border: 1px solid #a7f3d0;
      font-size: 0.89rem;
    }

    .feedback-banner.error {
      background: #fef2f2;
      color: #b91c1c;
      border-color: #fecaca;
    }

    .btn-link {
      background: none;
      border: none;
      cursor: pointer;
    }
  `,
})
export class FiscalComponent implements OnInit {
  private readonly fiscalApi = inject(FiscalApiService);

  isFiscalEnabled = false;
  businessName = '';
  cuit = '';
  taxCondition: TaxCondition = 'MONOTRIBUTO';
  pointOfSale = 1;
  grossIncomeNumber = '';
  fiscalAddress = '';
  activityStartDate = '';

  readonly isSaving = signal(false);
  readonly feedback = signal<{ text: string; isError: boolean } | null>(null);

  ngOnInit(): void {
    this.fiscalApi.getProfile().subscribe({
      next: (prof) => {
        this.isFiscalEnabled = prof.is_fiscal_enabled;
        this.businessName = prof.business_name ?? '';
        this.cuit = prof.cuit ?? '';
        this.taxCondition = prof.tax_condition;
        this.pointOfSale = prof.point_of_sale;
        this.grossIncomeNumber = prof.gross_income_number ?? '';
        this.fiscalAddress = prof.fiscal_address ?? '';
        this.activityStartDate = prof.activity_start_date ?? '';
      },
      error: () =>
        this.feedback.set({
          text: 'No se pudo cargar la configuración fiscal.',
          isError: true,
        }),
    });
  }

  onSave(): void {
    if (this.isSaving()) {
      return;
    }
    this.isSaving.set(true);
    this.fiscalApi
      .updateProfile({
        is_fiscal_enabled: this.isFiscalEnabled,
        business_name: this.businessName.trim() || null,
        cuit: this.cuit.trim() || null,
        tax_condition: this.taxCondition,
        point_of_sale: Math.max(1, Math.trunc(Number(this.pointOfSale) || 1)),
        gross_income_number: this.grossIncomeNumber.trim() || null,
        fiscal_address: this.fiscalAddress.trim() || null,
        activity_start_date: this.activityStartDate || null,
      })
      .subscribe({
        next: (saved) => {
          this.isSaving.set(false);
          this.cuit = saved.cuit ?? '';
          this.feedback.set({
            text: saved.is_fiscal_enabled
              ? 'Configuración fiscal activada y guardada correctamente.'
              : 'Modo ágil sin impuestos guardado correctamente.',
            isError: false,
          });
        },
        error: (err: unknown) => {
          this.isSaving.set(false);
          const detail =
            err instanceof HttpErrorResponse && err.error?.detail
              ? String(err.error.detail)
              : 'No se pudo guardar la configuración fiscal.';
          this.feedback.set({ text: detail, isError: true });
        },
      });
  }
}
