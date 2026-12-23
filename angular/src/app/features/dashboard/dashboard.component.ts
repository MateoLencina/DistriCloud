import { Component, OnInit, inject, signal } from '@angular/core';
import { AuthService } from '../../core/auth/auth.service';
import { ModuleSummary, SystemApiService } from '../../core/services/system-api.service';

@Component({
  selector: 'app-dashboard',
  template: `
    <section class="hero-card">
      <div>
        <h1>Hola, {{ auth.currentUser()?.full_name }} — Panel DistriCloud</h1>
        <p class="subtitle">
          ERP modular en la nube estilo Odoo: acceso multiusuario desde cualquier ciudad, con
          separación clara entre <strong>Pedidos de Compra</strong> (Proveedores) y
          <strong>Pedidos de Venta</strong> (Clientes / Kioscos).
        </p>
      </div>
    </section>

    <section class="flow-comparison" aria-label="Diferenciación Compras vs Ventas">
      <article class="flow-card purchase-card">
        <span class="flow-tag">Módulo Proveedores</span>
        <h2>Pedidos de Compra</h2>
        <ul>
          <li>
            <strong>Precio:</strong> Costo unitario (permite actualizar margen y precio de venta).
          </li>
          <li>
            <strong>Entrega:</strong> Pasa de <code>CONFIRMADO</code> a <code>ENTREGADO</code> y
            <strong>suma stock</strong>.
          </li>
          <li>
            <strong>Caja:</strong> Cada pago registrado genera un <strong>egreso</strong> de dinero.
          </li>
        </ul>
      </article>

      <article class="flow-card sale-card">
        <span class="flow-tag">Módulo Clientes / Kioscos</span>
        <h2>Pedidos de Venta</h2>
        <ul>
          <li>
            <strong>Precio:</strong> Precio de venta + promo por bulto (congela costo histórico).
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
      </article>
    </section>

    <section class="modules-grid" aria-label="Módulos del sistema">
      @for (mod of modules(); track mod.key) {
        <article class="module-card">
          <div class="module-header">
            <h3>{{ mod.name }}</h3>
            <span class="module-badge">{{ mod.status }}</span>
          </div>
          <p>{{ mod.description }}</p>
        </article>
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

    .flow-card {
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

    .flow-tag {
      font-size: 0.75rem;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--dc-muted);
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
      background: var(--dc-surface);
      border: 1px solid var(--dc-border);
      border-radius: 10px;
      padding: 1.15rem;
    }

    .module-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 0.5rem;
      margin-bottom: 0.5rem;
    }

    .module-header h3 {
      margin: 0;
      font-size: 1rem;
    }

    .module-badge {
      font-size: 0.72rem;
      background: #f1f5f9;
      color: var(--dc-muted);
      padding: 0.2rem 0.5rem;
      border-radius: 6px;
    }

    .module-card p {
      margin: 0;
      font-size: 0.88rem;
      color: var(--dc-muted);
      line-height: 1.45;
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
      description: 'Productos con costo, margen, precio de venta, promos por bulto y Kardex.',
      status: 'Iteración 1',
    },
    {
      key: 'purchases',
      name: 'Pedidos de Compra',
      description: 'Compras a proveedores: Confirmado → Entregado (+Stock) y pagos (-Caja).',
      status: 'Iteración 2',
    },
    {
      key: 'sales',
      name: 'Pedidos de Venta',
      description: 'Ventas a kioscos: Confirmado → Entregado (-Stock), cobros y cuenta corriente.',
      status: 'Iteración 2',
    },
    {
      key: 'cash-expenses',
      name: 'Cajas y Gastos',
      description: 'Saldos reales en efectivo y cuentas digitales, gastos operativos y arqueo.',
      status: 'Iteración 2-3',
    },
    {
      key: 'reports',
      name: 'Informes',
      description: 'Cuentas corrientes, ganancia neta real, valorización de stock y rankings.',
      status: 'Iteración 3',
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
}
