import { Component, OnInit, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { AuthService } from '../../core/auth/auth.service';
import { ModuleSummary, SystemApiService } from '../../core/services/system-api.service';

const ROUTE_BY_KEY: Record<string, string> = {
  'catalog-stock': '/catalogo',
  purchases: '/compras',
  sales: '/ventas',
  promotions: '/promociones',
  'cash-expenses': '/cajas',
  reports: '/informes',
  fiscal: '/ajustes',
  settings: '/ajustes',
};

@Component({
  selector: 'app-dashboard',
  imports: [RouterLink],
  template: `
    <section class="hero-card">
      <div>
        <h1>Hola, {{ auth.currentUser()?.full_name }} — Panel DistriCloud</h1>
        <p class="subtitle">
          Seleccioná cualquier módulo para operar: acceso multiusuario en la nube con separación
          clara entre <strong>Pedidos de Compra</strong> (Proveedores) y
          <strong>Pedidos de Venta</strong> (Clientes / Kioscos).
        </p>
      </div>
    </section>

    <section class="flow-comparison" aria-label="Accesos rápidos a Compras y Ventas">
      <a routerLink="/compras" class="flow-card purchase-card interactive-card">
        <div class="card-head">
          <span class="flow-tag">Módulo Proveedores</span>
          <span class="go-arrow">Abrir Compras →</span>
        </div>
        <h2>Pedidos de Compra</h2>
        <ul>
          <li>
            <strong>Precio:</strong> Costo unitario editable + descuentos por línea o globales.
          </li>
          <li>
            <strong>Entrega:</strong> Pasa de <code>CONFIRMADO</code> a <code>ENTREGADO</code> y
            <strong>suma stock</strong>.
          </li>
          <li>
            <strong>Caja:</strong> Cada pago registrado genera un <strong>egreso</strong> de dinero.
          </li>
        </ul>
      </a>

      <a routerLink="/ventas" class="flow-card sale-card interactive-card">
        <div class="card-head">
          <span class="flow-tag">Módulo Clientes / Kioscos</span>
          <span class="go-arrow sale-arrow">Abrir Ventas →</span>
        </div>
        <h2>Pedidos de Venta</h2>
        <ul>
          <li>
            <strong>Precio:</strong> Precio de venta editable + descuentos (congela costo histórico).
          </li>
          <li>
            <strong>Entrega:</strong> Pasa de <code>CONFIRMADO</code> a <code>ENTREGADO</code> y
            <strong>descuenta stock</strong>.
          </li>
          <li>
            <strong>Caja y Cta. Cte.:</strong> Cobro total, parcial o saldo deudor en cuenta
            corriente.
          </li>
        </ul>
      </a>
    </section>

    <section class="modules-grid" aria-label="Todos los módulos del sistema">
      @for (mod of modules(); track mod.key) {
        <a [routerLink]="resolveRoute(mod)" class="module-card interactive-card">
          <div class="module-header">
            <h3>{{ mod.name }}</h3>
            <span class="module-badge">{{ normalizeStatus(mod.status) }}</span>
          </div>
          <p>{{ mod.description }}</p>
          <span class="module-cta">Ingresar al módulo →</span>
        </a>
      }
    </section>
  `,
  styles: `
    :host {
      display: flex;
      flex-direction: column;
      gap: 1.5rem;
    }

    .hero-card {
      background: var(--dc-surface);
      border: 1px solid var(--dc-border);
      border-radius: 10px;
      padding: 1.5rem;
    }

    .hero-card h1 {
      margin: 0 0 0.5rem;
      font-size: 1.4rem;
    }

    .subtitle {
      margin: 0;
      color: var(--dc-muted);
      line-height: 1.5;
    }

    .flow-comparison {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
      gap: 1rem;
    }

    .interactive-card {
      text-decoration: none;
      color: inherit;
      cursor: pointer;
      transition:
        transform 0.16s ease,
        box-shadow 0.16s ease,
        border-color 0.16s ease;
    }

    .interactive-card:hover {
      transform: translateY(-3px);
      box-shadow: 0 10px 22px rgba(15, 23, 42, 0.08);
      border-color: #cbd5e1;
    }

    .flow-card {
      display: block;
      background: var(--dc-surface);
      border: 1px solid var(--dc-border);
      border-radius: 10px;
      padding: 1.25rem;
      border-top-width: 4px;
    }

    .purchase-card {
      border-top-color: var(--dc-purchase);
    }

    .sale-card {
      border-top-color: var(--dc-sale);
    }

    .card-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
    }

    .flow-tag {
      font-size: 0.75rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--dc-muted);
    }

    .go-arrow {
      font-size: 0.8rem;
      font-weight: 700;
      color: var(--dc-purchase);
    }

    .sale-arrow {
      color: var(--dc-sale);
    }

    .flow-card h2 {
      margin: 0.35rem 0 0.75rem;
      font-size: 1.15rem;
    }

    .flow-card ul {
      margin: 0;
      padding-left: 1.2rem;
      line-height: 1.6;
      font-size: 0.92rem;
    }

    .modules-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 1rem;
    }

    .module-card {
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      background: var(--dc-surface);
      border: 1px solid var(--dc-border);
      border-radius: 10px;
      padding: 1.15rem;
      gap: 0.65rem;
    }

    .module-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 0.5rem;
    }

    .module-header h3 {
      margin: 0;
      font-size: 1rem;
    }

    .module-badge {
      font-size: 0.72rem;
      font-weight: 600;
      background: #ecfdf5;
      color: #065f46;
      padding: 0.2rem 0.55rem;
      border-radius: 999px;
    }

    .module-card p {
      margin: 0;
      font-size: 0.88rem;
      color: var(--dc-muted);
      line-height: 1.45;
    }

    .module-cta {
      font-size: 0.8rem;
      font-weight: 600;
      color: var(--dc-topbar-bg);
    }
  `,
})
export class DashboardComponent implements OnInit {
  readonly auth = inject(AuthService);
  private readonly systemApi = inject(SystemApiService);

  readonly modules = signal<ModuleSummary[]>([
    {
      key: 'catalog-stock',
      name: 'Catálogo y Stock',
      description: 'Productos con doble costo comparativo, margen automático, redondeo y Kardex.',
      route: '/catalogo',
      status: 'Activo',
    },
    {
      key: 'purchases',
      name: 'Pedidos de Compra',
      description: 'Compras a proveedores: Confirmado → Entregado (+Stock) y pagos (-Caja).',
      route: '/compras',
      status: 'Activo',
    },
    {
      key: 'sales',
      name: 'Pedidos de Venta y Cta. Cte.',
      description: 'Ventas a kioscos: Confirmado → Entregado (-Stock), cobros y cuenta corriente.',
      route: '/ventas',
      status: 'Activo',
    },
    {
      key: 'promotions',
      name: 'Promos y Ofertas (🏷️)',
      description: 'Precios temporales, ofertas por bulto, MxN, dto. por rubro y monto de factura.',
      route: '/promociones',
      status: 'Activo',
    },
    {
      key: 'cash-expenses',
      name: 'Cajas y Gastos',
      description: 'Saldos reales en efectivo y cuentas digitales, gastos operativos y arqueo.',
      route: '/cajas',
      status: 'Activo',
    },
    {
      key: 'reports',
      name: 'Informes Gerenciales',
      description: 'Ganancia neta real, cuentas corrientes, flujo de cajas, stock y rankings.',
      route: '/informes',
      status: 'Activo',
    },
    {
      key: 'settings',
      name: 'Ajustes y Facturación (⚙️)',
      description: 'Modo oscuro, reglas comerciales, cajas, ARCA opcional, usuarios y respaldos.',
      route: '/ajustes',
      status: 'Activo',
    },
  ]);

  ngOnInit(): void {
    this.systemApi.getOverview().subscribe({
      next: (overview) => {
        if (overview.modules.length > 0) {
          this.modules.set(overview.modules);
        }
      },
    });
  }

  resolveRoute(mod: ModuleSummary): string {
    return mod.route || ROUTE_BY_KEY[mod.key] || '/';
  }

  normalizeStatus(raw: string): string {
    return raw.startsWith('planned') ? 'Activo' : raw;
  }
}
