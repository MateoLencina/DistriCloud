import { CurrencyPipe, DatePipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { AuthService } from '../../core/auth/auth.service';
import { OrderDeliveryStatus, PaymentStatus } from '../../core/purchases/purchases.models';
import {
  ExecutiveDashboard,
  ModuleSummary,
  SystemApiService,
} from '../../core/services/system-api.service';

const ROUTE_BY_KEY: Record<string, string> = {
  'catalog-stock': '/catalogo',
  purchases: '/compras',
  sales: '/ventas',
  'contacts-accounts': '/contactos',
  promotions: '/promociones',
  'cash-expenses': '/cajas',
  reports: '/informes',
  fiscal: '/ajustes',
  settings: '/ajustes',
};

const EMPTY_DASHBOARD: ExecutiveDashboard = {
  company_name: 'DistriCloud',
  sales_draft_count: 0,
  sales_to_deliver_count: 0,
  sales_unpaid_count: 0,
  purchases_to_receive_count: 0,
  purchases_unpaid_count: 0,
  today_orders_count: 0,
  today_sales_total: '0.00',
  month_delivered_revenue: '0.00',
  month_net_profit: '0.00',
  month_net_margin_percent: '0.0',
  total_cash_balance: '0.00',
  total_receivable: '0.00',
  total_payable: '0.00',
  active_products_count: 0,
  critical_stock_count: 0,
  customers_count: 0,
  suppliers_count: 0,
  active_promotions_count: 0,
  agenda_overdue_count: 0,
  agenda_today_count: 0,
  recent_sales: [],
  recent_purchases: [],
};

@Component({
  selector: 'app-dashboard',
  imports: [RouterLink, CurrencyPipe, DatePipe],
  template: `
    <header class="action-bar">
      <div>
        <span class="exec-eyebrow">Tablero Ejecutivo • {{ dashboard().company_name }}</span>
        <h1>Resumen Operativo — {{ auth.currentUser()?.full_name }}</h1>
        <p class="subtitle">
          Indicadores financieros, colas de despacho y control comercial en tiempo real sin
          planillas externas.
        </p>
      </div>

      <div class="exec-shortcuts">
        <a routerLink="/mostrador" class="btn-primary link-btn-solid">Mostrador POS</a>
        <a routerLink="/ventas" class="btn-secondary link-btn-outline">+ Pedido de Venta</a>
        <a routerLink="/compras" class="btn-secondary link-btn-outline">+ Pedido de Compra</a>
        <a routerLink="/logistica" class="btn-secondary link-btn-outline">Logística</a>
        <a routerLink="/agenda" class="btn-secondary link-btn-outline">Agenda</a>
        <button
          type="button"
          class="btn-secondary"
          [disabled]="loading()"
          (click)="reloadDashboard()"
        >
          {{ loading() ? 'Actualizando...' : 'Actualizar' }}
        </button>
      </div>
    </header>

    <section class="exec-kpi-grid" aria-label="Indicadores financieros clave">
      <a routerLink="/ventas" class="exec-kpi-card sale-accent">
        <span class="kpi-label">Ventas Registradas Hoy</span>
        <strong class="kpi-value">
          {{ todaySalesAmount() | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}
        </strong>
        <span class="kpi-meta">
          {{ dashboard().today_orders_count }}
          {{ dashboard().today_orders_count === 1 ? 'pedido emitido hoy' : 'pedidos emitidos hoy' }}
        </span>
      </a>

      <a routerLink="/informes" class="exec-kpi-card brand-accent">
        <span class="kpi-label">Facturación Entregada del Mes</span>
        <strong class="kpi-value">
          {{ monthRevenueAmount() | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}
        </strong>
        <span class="kpi-meta" [class.pos-text]="monthProfitAmount() >= 0" [class.neg-text]="monthProfitAmount() < 0">
          Ganancia neta: {{ monthProfitAmount() | currency: 'ARS' : 'symbol-narrow' : '1.0-0' }}
          ({{ dashboard().month_net_margin_percent }}%)
        </span>
      </a>

      <a routerLink="/cajas" class="exec-kpi-card teal-accent">
        <span class="kpi-label">Liquidez en Cajas y Cuentas</span>
        <strong class="kpi-value" [class.neg-text]="cashBalanceAmount() < 0">
          {{ cashBalanceAmount() | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}
        </strong>
        <span class="kpi-meta">Saldo consolidado en efectivo y billeteras</span>
      </a>

      <a routerLink="/informes" class="exec-kpi-card purchase-accent">
        <span class="kpi-label">Cuentas Corrientes (A Cobrar)</span>
        <strong class="kpi-value">
          {{ receivableAmount() | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}
        </strong>
        <span class="kpi-meta">
          A pagar a proveedores:
          <strong>{{ payableAmount() | currency: 'ARS' : 'symbol-narrow' : '1.0-0' }}</strong>
        </span>
      </a>
    </section>

    <section class="work-queues-grid" aria-label="Bandeja operativa del día">
      <a routerLink="/ventas" class="queue-tile" [class.has-pending]="dashboard().sales_to_deliver_count > 0">
        <div class="queue-head">
          <span class="queue-title">Ventas por Entregar</span>
          <span class="queue-count">{{ dashboard().sales_to_deliver_count }}</span>
        </div>
        <small>{{ dashboard().sales_unpaid_count }} pedidos con saldo a cobrar</small>
      </a>

      <a routerLink="/ventas" class="queue-tile" [class.has-pending]="dashboard().sales_draft_count > 0">
        <div class="queue-head">
          <span class="queue-title">Presupuestos Borrador</span>
          <span class="queue-count">{{ dashboard().sales_draft_count }}</span>
        </div>
        <small>Pendientes de confirmación comercial</small>
      </a>

      <a routerLink="/compras" class="queue-tile" [class.has-pending]="dashboard().purchases_to_receive_count > 0">
        <div class="queue-head">
          <span class="queue-title">Compras por Recibir</span>
          <span class="queue-count">{{ dashboard().purchases_to_receive_count }}</span>
        </div>
        <small>{{ dashboard().purchases_unpaid_count }} boletas pendientes de pago</small>
      </a>

      <a routerLink="/catalogo" class="queue-tile" [class.alert-pending]="dashboard().critical_stock_count > 0">
        <div class="queue-head">
          <span class="queue-title">Stock Crítico / Bajo Mínimo</span>
          <span class="queue-count">{{ dashboard().critical_stock_count }}</span>
        </div>
        <small>Sobre {{ dashboard().active_products_count }} artículos activos</small>
      </a>

      <a routerLink="/promociones" class="queue-tile">
        <div class="queue-head">
          <span class="queue-title">Promos Vigentes Hoy</span>
          <span class="queue-count">{{ dashboard().active_promotions_count }}</span>
        </div>
        <small>
          {{ dashboard().customers_count }} clientes • {{ dashboard().suppliers_count }} proveedores
        </small>
      </a>

      <a
        routerLink="/agenda"
        class="queue-tile"
        [class.alert-pending]="(dashboard().agenda_overdue_count ?? 0) > 0"
        [class.has-pending]="(dashboard().agenda_today_count ?? 0) > 0"
      >
        <div class="queue-head">
          <span class="queue-title">Agenda y Vencimientos</span>
          <span class="queue-count">
            {{ (dashboard().agenda_overdue_count ?? 0) + (dashboard().agenda_today_count ?? 0) }}
          </span>
        </div>
        <small>
          {{ dashboard().agenda_overdue_count ?? 0 }} vencido(s) •
          {{ dashboard().agenda_today_count ?? 0 }} para hoy
        </small>
      </a>
    </section>

    <section class="recent-activity-grid" aria-label="Últimas operaciones registradas">
      <div class="panel-card">
        <div class="section-head">
          <h2>Últimos Pedidos de Venta</h2>
          <a routerLink="/ventas" class="section-link">Ver todos →</a>
        </div>
        @if (dashboard().recent_sales.length === 0) {
          <p class="empty-box">Aún no hay pedidos de venta registrados.</p>
        } @else {
          <div class="table-scroll">
            <table class="erp-table">
              <thead>
                <tr>
                  <th>Número</th>
                  <th>Fecha</th>
                  <th>Cliente</th>
                  <th>Estado</th>
                  <th class="num">Total</th>
                </tr>
              </thead>
              <tbody>
                @for (ord of dashboard().recent_sales; track ord.id) {
                  <tr>
                    <td><span class="order-num-code">{{ ord.order_number }}</span></td>
                    <td>{{ ord.created_at | date: 'dd/MM HH:mm' }}</td>
                    <td class="strong">{{ ord.party_name }}</td>
                    <td>
                      <span
                        class="badge"
                        [class.draft]="ord.delivery_status === 'DRAFT'"
                        [class.delivered]="ord.delivery_status === 'DELIVERED'"
                      >
                        {{ deliveryLabel(ord.delivery_status) }}
                      </span>
                    </td>
                    <td class="num strong">
                      {{ ord.total_amount | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        }
      </div>

      <div class="panel-card">
        <div class="section-head">
          <h2>Últimos Pedidos de Compra</h2>
          <a routerLink="/compras" class="section-link">Ver todos →</a>
        </div>
        @if (dashboard().recent_purchases.length === 0) {
          <p class="empty-box">Aún no hay pedidos de compra registrados.</p>
        } @else {
          <div class="table-scroll">
            <table class="erp-table">
              <thead>
                <tr>
                  <th>Número</th>
                  <th>Fecha</th>
                  <th>Proveedor</th>
                  <th>Pago</th>
                  <th class="num">Total</th>
                </tr>
              </thead>
              <tbody>
                @for (ord of dashboard().recent_purchases; track ord.id) {
                  <tr>
                    <td><span class="order-num-code">{{ ord.order_number }}</span></td>
                    <td>{{ ord.created_at | date: 'dd/MM HH:mm' }}</td>
                    <td class="strong">{{ ord.party_name }}</td>
                    <td>
                      <span
                        class="badge"
                        [class.delivered]="ord.payment_status === 'PAID'"
                        [class.partial]="ord.payment_status === 'PARTIAL'"
                      >
                        {{ paymentLabel(ord.payment_status, 'purchase') }}
                      </span>
                    </td>
                    <td class="num strong">
                      {{ ord.total_amount | currency: 'ARS' : 'symbol-narrow' : '1.2-2' }}
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        }
      </div>
    </section>

    <section class="modules-grid" aria-label="Todos los módulos del sistema">
      @for (mod of modules(); track mod.key) {
        <a [routerLink]="resolveRoute(mod)" class="module-card">
          <div class="module-header">
            <h3>{{ mod.name }}</h3>
            <span class="module-badge">{{ normalizeStatus(mod.status) }}</span>
          </div>
          <p>{{ mod.description }}</p>
          <span class="module-cta">Abrir módulo →</span>
        </a>
      }
    </section>
  `,
  styles: `
    :host { display: flex; flex-direction: column; gap: 1.05rem; }
    .action-bar { display: flex; justify-content: space-between; align-items: center; gap: 1rem; flex-wrap: wrap; }
    .exec-eyebrow { font-size: 0.72rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; color: var(--dc-accent); }
    .action-bar h1 { margin: 0.15rem 0; font-size: 1.32rem; }
    .subtitle { margin: 0; font-size: 0.88rem; color: var(--dc-muted); }
    .exec-shortcuts { display: flex; align-items: center; gap: 0.45rem; flex-wrap: wrap; }
    .exec-kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 0.85rem; }
    .exec-kpi-card {
      background: var(--dc-surface); border: 1px solid var(--dc-border); border-top-width: 3px;
      border-radius: var(--dc-radius); padding: 0.95rem 1.05rem; text-decoration: none; color: inherit;
      display: flex; flex-direction: column; gap: 0.28rem; transition: border-color 0.14s, box-shadow 0.14s;
    }
    .exec-kpi-card:hover, .queue-tile:hover, .module-card:hover {
      border-color: var(--dc-border-strong); box-shadow: 0 4px 12px rgba(15, 23, 42, 0.06);
    }
    .sale-accent { border-top-color: var(--dc-sale); }
    .brand-accent { border-top-color: var(--dc-topbar-bg); }
    .teal-accent { border-top-color: var(--dc-accent); }
    .purchase-accent { border-top-color: var(--dc-purchase); }
    .kpi-label { font-size: 0.74rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.03em; color: var(--dc-muted); }
    .kpi-value { font-size: 1.48rem; line-height: 1.2; }
    .kpi-meta { font-size: 0.79rem; color: var(--dc-muted); }
    .pos-text { color: #047857; font-weight: 600; }
    .neg-text { color: #dc2626; font-weight: 600; }
    .work-queues-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 0.75rem; }
    .queue-tile {
      background: var(--dc-surface); border: 1px solid var(--dc-border); border-radius: var(--dc-radius);
      padding: 0.8rem 0.95rem; text-decoration: none; color: inherit; display: flex; flex-direction: column; gap: 0.3rem;
    }
    .queue-tile.has-pending { border-left: 3px solid var(--dc-topbar-bg); }
    .queue-tile.alert-pending { border-left: 3px solid #dc2626; }
    .queue-head { display: flex; justify-content: space-between; align-items: center; gap: 0.5rem; }
    .queue-title { font-size: 0.85rem; font-weight: 700; }
    .queue-count {
      font-size: 1rem; font-weight: 800; padding: 0.1rem 0.48rem; border-radius: 4px;
      background: var(--dc-surface-subtle); font-variant-numeric: tabular-nums;
    }
    .queue-tile small { font-size: 0.76rem; color: var(--dc-muted); }
    .recent-activity-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(380px, 1fr)); gap: 0.9rem; }
    .panel-card { background: var(--dc-surface); border: 1px solid var(--dc-border); padding: 1rem 1.1rem; }
    .section-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.65rem; }
    .section-head h2 { margin: 0; font-size: 0.98rem; }
    .section-link { font-size: 0.8rem; font-weight: 600; color: var(--dc-accent); text-decoration: none; }
    .table-scroll { overflow-x: auto; }
    .strong { font-weight: 600; }
    .empty-box { margin: 0.5rem 0; font-size: 0.85rem; color: var(--dc-muted); }
    .modules-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(215px, 1fr)); gap: 0.75rem; }
    .module-card {
      display: flex; flex-direction: column; justify-content: space-between; background: var(--dc-surface);
      border: 1px solid var(--dc-border); border-radius: var(--dc-radius); padding: 0.9rem 1rem;
      gap: 0.45rem; text-decoration: none; color: inherit;
    }
    .module-header { display: flex; justify-content: space-between; align-items: center; gap: 0.4rem; }
    .module-header h3 { margin: 0; font-size: 0.92rem; }
    .module-badge { font-size: 0.69rem; font-weight: 700; background: #ecfdf5; color: #065f46; padding: 0.14rem 0.45rem; border-radius: 4px; }
    .module-card p { margin: 0; font-size: 0.81rem; color: var(--dc-muted); line-height: 1.4; }
    .module-cta { font-size: 0.78rem; font-weight: 600; color: var(--dc-topbar-bg); }
  `,
})
export class DashboardComponent implements OnInit {
  readonly auth = inject(AuthService);
  private readonly systemApi = inject(SystemApiService);

  readonly loading = signal(false);
  readonly dashboard = signal<ExecutiveDashboard>(EMPTY_DASHBOARD);

  readonly todaySalesAmount = computed(() => Number(this.dashboard().today_sales_total));
  readonly monthRevenueAmount = computed(() => Number(this.dashboard().month_delivered_revenue));
  readonly monthProfitAmount = computed(() => Number(this.dashboard().month_net_profit));
  readonly cashBalanceAmount = computed(() => Number(this.dashboard().total_cash_balance));
  readonly receivableAmount = computed(() => Number(this.dashboard().total_receivable));
  readonly payableAmount = computed(() => Number(this.dashboard().total_payable));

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
      description: 'Ventas a clientes: Confirmado → Entregado (-Stock), cobros y cuenta corriente.',
      route: '/ventas',
      status: 'Activo',
    },
    {
      key: 'contacts-accounts',
      name: 'Contactos y Ctas. Ctes.',
      description: 'Directorio 360°, extractos imprimibles, cobros/pagos FIFO y devoluciones.',
      route: '/contactos',
      status: 'Activo',
    },
    {
      key: 'promotions',
      name: 'Promos y Ofertas',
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
      name: 'Ajustes y Facturación',
      description: 'Apariencia, diseñador de comprobantes, reglas, cajas, ARCA, equipo y backups.',
      route: '/ajustes',
      status: 'Activo',
    },
  ]);

  ngOnInit(): void {
    this.reloadDashboard();
    this.systemApi.getOverview().subscribe({
      next: (overview) => {
        if (overview.modules.length > 0) {
          this.modules.set(overview.modules);
        }
      },
    });
  }

  reloadDashboard(): void {
    this.loading.set(true);
    this.systemApi.getExecutiveDashboard().subscribe({
      next: (data) => {
        this.dashboard.set(data);
        this.loading.set(false);
      },
      error: () => {
        this.loading.set(false);
      },
    });
  }

  deliveryLabel(status: OrderDeliveryStatus): string {
    if (status === 'DRAFT') return 'Borrador';
    if (status === 'CONFIRMED') return 'Confirmado';
    if (status === 'DELIVERED') return 'Entregado';
    return 'Cancelado';
  }

  paymentLabel(status: PaymentStatus, mode: 'sale' | 'purchase'): string {
    if (status === 'PAID') return mode === 'sale' ? 'Cobrado' : 'Pagado';
    if (status === 'PARTIAL') return 'Parcial';
    return 'Pendiente';
  }

  resolveRoute(mod: ModuleSummary): string {
    return mod.route || ROUTE_BY_KEY[mod.key] || '/';
  }

  normalizeStatus(raw: string): string {
    return raw.startsWith('planned') ? 'Activo' : raw;
  }
}
