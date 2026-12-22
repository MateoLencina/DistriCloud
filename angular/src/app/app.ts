import { Component, OnInit, inject, signal } from '@angular/core';
import { ModuleSummary, SystemApiService } from './core/services/system-api.service';

@Component({
  selector: 'app-root',
  templateUrl: './app.html',
  styleUrl: './app.css',
})
export class App implements OnInit {
  private readonly systemApi = inject(SystemApiService);

  readonly brandName = 'DistriCloud';
  readonly apiConnected = signal<boolean>(false);
  readonly activeSection = signal<string>('overview');

  readonly defaultModules: ModuleSummary[] = [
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
  ];

  readonly modules = signal<ModuleSummary[]>(this.defaultModules);

  ngOnInit(): void {
    this.systemApi.getOverview().subscribe({
      next: (overview) => {
        this.apiConnected.set(true);
        if (overview.modules.length > 0) {
          this.modules.set(overview.modules);
        }
      },
      error: () => {
        this.apiConnected.set(false);
      },
    });
  }

  selectSection(key: string): void {
    this.activeSection.set(key);
  }
}
