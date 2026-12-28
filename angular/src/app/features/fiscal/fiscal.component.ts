import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { FiscalApiService } from '../../core/fiscal/fiscal-api.service';
import { ArcaEnvironment, TaxCondition } from '../../core/fiscal/fiscal.models';

@Component({
  selector: 'app-fiscal',
  imports: [FormsModule],
  template: `
    <div class="fiscal-page">
      <header class="action-bar">
        <div>
          <span class="module-tag">Configuración Legal Argentina (100% Opcional)</span>
          <h1>Datos Fiscales e Integración ARCA (CAE y QR)</h1>
          <p class="subtitle">
            Usá DistriCloud sin impuestos (Comprobante X), probá CAE + QR al instante en modo
            Simulación, o conectá tu certificado digital de Homologación / Producción de ARCA.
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
                Activo: los Pedidos de Venta determinarán automáticamente Factura A, B o C.
              } @else {
                Desactivado (Modo Ágil): no se exige ningún dato fiscal y se emite Comprobante X.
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
            <label for="f_pos">Punto de Venta ARCA (ej. 1 → 00001)</label>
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

          <div class="field full-span arca-box">
            <div class="arca-head">
              <div>
                <strong>Conexión Electrónica Web Services ARCA (WSAA / WSFEv1)</strong>
                <span class="switch-desc">
                  Elegí <em>Simulación</em> para probar CAE y Código QR sin certificado, o
                  <em>Homologación / Producción</em> con tu certificado digital X.509.
                </span>
              </div>
              <div class="status-pills">
                <span class="pill" [class.ok]="hasPrivateKey()">
                  Clave (.key): {{ hasPrivateKey() ? 'Guardada' : 'Pendiente' }}
                </span>
                <span class="pill" [class.ok]="hasCertificate()">
                  Certificado (.crt): {{ hasCertificate() ? 'Cargado' : 'Pendiente' }}
                </span>
              </div>
            </div>

            <div class="fiscal-grid">
              <div class="field">
                <label for="f_env">Modo de Conexión ARCA</label>
                <select id="f_env" [(ngModel)]="arcaEnvironment" name="arcaEnvironment">
                  <option value="DISABLED">Desactivado (Sin CAE electrónico)</option>
                  <option value="SIMULATION">
                    Simulación Local (Genera CAE y QR de prueba sin certificado)
                  </option>
                  <option value="HOMOLOGATION">
                    Homologación Oficial ARCA (Testing con certificado WSASS)
                  </option>
                  <option value="PRODUCTION">
                    Producción Oficial ARCA (Facturación electrónica legal real)
                  </option>
                </select>
              </div>

              @if (arcaEnvironment === 'HOMOLOGATION' || arcaEnvironment === 'PRODUCTION') {
                <div class="field">
                  <label>Paso 1: Generar pedido CSR (sin OpenSSL)</label>
                  <button
                    type="button"
                    class="btn-secondary"
                    [disabled]="isGeneratingCsr() || cuit.trim().length < 11"
                    (click)="onGenerateCsr()"
                  >
                    {{
                      isGeneratingCsr()
                        ? 'Generando...'
                        : 'Generar Clave + Descargar Pedido .CSR'
                    }}
                  </button>
                </div>

                <div class="field">
                  <label for="crt_file">Paso 2: Subir Certificado .CRT devuelto por ARCA</label>
                  <input
                    id="crt_file"
                    type="file"
                    accept=".crt,.pem,.cer"
                    (change)="onPemFileSelected($event, 'cert')"
                  />
                </div>

                <div class="field">
                  <label for="key_file">Clave Privada .KEY (solo si no usaste Paso 1)</label>
                  <input
                    id="key_file"
                    type="file"
                    accept=".key,.pem"
                    (change)="onPemFileSelected($event, 'key')"
                  />
                </div>
              }
            </div>
          </div>

          <div class="full-span actions-end">
            @if (arcaEnvironment !== 'DISABLED') {
              <button
                type="button"
                class="btn-secondary"
                [disabled]="isTesting()"
                (click)="onTestConnection()"
              >
                {{ isTesting() ? 'Probando...' : 'Probar Conexión ARCA' }}
              </button>
            }
            <button type="submit" class="btn-primary" [disabled]="isSaving()">
              {{ isSaving() ? 'Guardando...' : 'Guardar Configuración Fiscal' }}
            </button>
          </div>
        </form>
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

    .switch-banner,
    .arca-box {
      padding: 0.95rem 1rem;
      border-radius: 9px;
      background: #f8fafc;
      border: 1px solid var(--dc-border);
    }

    .switch-banner {
      display: flex;
      align-items: flex-start;
      gap: 0.75rem;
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
      font-size: 0.83rem;
      color: var(--dc-muted);
      margin-top: 0.2rem;
    }

    .arca-head {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 0.75rem;
      flex-wrap: wrap;
    }

    .status-pills {
      display: flex;
      gap: 0.45rem;
      flex-wrap: wrap;
    }

    .pill {
      font-size: 0.76rem;
      font-weight: 600;
      padding: 0.2rem 0.55rem;
      border-radius: 999px;
      background: #fef3c7;
      color: #92400e;
    }

    .pill.ok {
      background: #ecfdf5;
      color: #065f46;
    }

    .fiscal-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
      gap: 0.95rem;
      margin-top: 1rem;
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
      font-size: 0.88rem;
    }

    .actions-end {
      display: flex;
      justify-content: flex-end;
      gap: 0.6rem;
      flex-wrap: wrap;
    }

    .btn-primary,
    .btn-secondary {
      padding: 0.55rem 1rem;
      border-radius: 7px;
      font-weight: 600;
      font-size: 0.86rem;
      cursor: pointer;
      border: 1px solid var(--dc-border);
    }

    .btn-primary {
      background: var(--dc-topbar-bg);
      border-color: var(--dc-topbar-bg);
      color: #fff;
    }

    .btn-secondary {
      background: #fff;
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
  arcaEnvironment: ArcaEnvironment = 'DISABLED';

  pendingCertificatePem: string | null = null;
  pendingPrivateKeyPem: string | null = null;

  readonly hasCertificate = signal(false);
  readonly hasPrivateKey = signal(false);
  readonly isSaving = signal(false);
  readonly isGeneratingCsr = signal(false);
  readonly isTesting = signal(false);
  readonly feedback = signal<{ text: string; isError: boolean } | null>(null);

  ngOnInit(): void {
    this.fiscalApi.getProfile().subscribe({
      next: (prof) => this.applyProfile(prof),
      error: () =>
        this.feedback.set({
          text: 'No se pudo cargar la configuración fiscal.',
          isError: true,
        }),
    });
  }

  async onPemFileSelected(event: Event, kind: 'cert' | 'key'): Promise<void> {
    const inputEl = event.target as HTMLInputElement;
    const file = inputEl.files && inputEl.files.length > 0 ? inputEl.files[0] : null;
    if (!file) {
      return;
    }
    const text = await file.text();
    if (kind === 'cert') {
      this.pendingCertificatePem = text;
    } else {
      this.pendingPrivateKeyPem = text;
    }
  }

  onGenerateCsr(): void {
    if (this.isGeneratingCsr() || this.cuit.trim().length < 11) {
      return;
    }
    this.isGeneratingCsr.set(true);
    this.fiscalApi.generateCsr(this.cuit.trim(), this.businessName.trim() || null).subscribe({
      next: (res) => {
        this.isGeneratingCsr.set(false);
        this.hasPrivateKey.set(res.private_key_saved);
        const blob = new Blob([res.csr_pem], { type: 'application/pkcs10' });
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = res.filename;
        link.click();
        URL.revokeObjectURL(url);
        this.feedback.set({
          text: `Clave privada guardada y archivo '${res.filename}' descargado. Subilo en WSASS / Certificados Digitales de ARCA para obtener tu .crt.`,
          isError: false,
        });
      },
      error: (err: unknown) => {
        this.isGeneratingCsr.set(false);
        this.handleHttpError(err, 'No se pudo generar el pedido CSR.');
      },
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
        arca_environment: this.arcaEnvironment,
        certificate_pem: this.pendingCertificatePem,
        private_key_pem: this.pendingPrivateKeyPem,
      })
      .subscribe({
        next: (saved) => {
          this.isSaving.set(false);
          this.pendingCertificatePem = null;
          this.pendingPrivateKeyPem = null;
          this.applyProfile(saved);
          this.feedback.set({
            text: saved.is_fiscal_enabled
              ? 'Configuración fiscal y modo ARCA guardados correctamente.'
              : 'Modo ágil sin impuestos guardado correctamente.',
            isError: false,
          });
        },
        error: (err: unknown) => {
          this.isSaving.set(false);
          this.handleHttpError(err, 'No se pudo guardar la configuración fiscal.');
        },
      });
  }

  onTestConnection(): void {
    if (this.isTesting()) {
      return;
    }
    this.isTesting.set(true);
    this.fiscalApi.testConnection().subscribe({
      next: (res) => {
        this.isTesting.set(false);
        this.feedback.set({ text: res.message, isError: !res.ok });
      },
      error: (err: unknown) => {
        this.isTesting.set(false);
        this.handleHttpError(err, 'Falló la prueba de conexión con ARCA.');
      },
    });
  }

  private applyProfile(prof: {
    is_fiscal_enabled: boolean;
    business_name: string | null;
    cuit: string | null;
    tax_condition: TaxCondition;
    point_of_sale: number;
    gross_income_number: string | null;
    fiscal_address: string | null;
    activity_start_date: string | null;
    arca_environment?: ArcaEnvironment;
    has_certificate?: boolean;
    has_private_key?: boolean;
  }): void {
    this.isFiscalEnabled = prof.is_fiscal_enabled;
    this.businessName = prof.business_name ?? '';
    this.cuit = prof.cuit ?? '';
    this.taxCondition = prof.tax_condition;
    this.pointOfSale = prof.point_of_sale;
    this.grossIncomeNumber = prof.gross_income_number ?? '';
    this.fiscalAddress = prof.fiscal_address ?? '';
    this.activityStartDate = prof.activity_start_date ?? '';
    this.arcaEnvironment = prof.arca_environment ?? 'DISABLED';
    this.hasCertificate.set(Boolean(prof.has_certificate));
    this.hasPrivateKey.set(Boolean(prof.has_private_key));
  }

  private handleHttpError(err: unknown, fallback: string): void {
    const detail =
      err instanceof HttpErrorResponse && err.error?.detail ? String(err.error.detail) : fallback;
    this.feedback.set({ text: detail, isError: true });
  }
}
