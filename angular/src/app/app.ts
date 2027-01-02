import { Component, DestroyRef, HostListener, OnInit, computed, inject, signal } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { AuthService } from './core/auth/auth.service';
import { SystemApiService } from './core/services/system-api.service';
import { SettingsApiService } from './core/settings/settings-api.service';
import { ThemeService } from './core/theme/theme.service';

export type ApiConnectionState = 'online' | 'waking' | 'offline';

export interface AppLauncherItem {
  label: string;
  subtitle: string;
  route: string;
  exact?: boolean;
  accent: string;
  icon:
    | 'dashboard'
    | 'catalog'
    | 'purchases'
    | 'sales'
    | 'pos'
    | 'logistics'
    | 'agenda'
    | 'contacts'
    | 'promos'
    | 'cash'
    | 'reports'
    | 'settings';
}

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  templateUrl: './app.html',
  styleUrl: './app.css',
})
export class App implements OnInit {
  readonly auth = inject(AuthService);
  readonly theme = inject(ThemeService);
  readonly settingsApi = inject(SettingsApiService);
  private readonly systemApi = inject(SystemApiService);
  private readonly destroyRef = inject(DestroyRef);

  readonly apiState = signal<ApiConnectionState>('waking');
  readonly apiConnected = computed(() => this.apiState() === 'online');
  readonly appMenuOpen = signal(false);

  readonly appLauncherItems: AppLauncherItem[] = [
    {
      label: 'Tablero Ejecutivo',
      subtitle: 'KPIs y operación del día',
      route: '/',
      exact: true,
      accent: '#714b67',
      icon: 'dashboard',
    },
    {
      label: 'Catálogo y Stock',
      subtitle: 'Productos, precios y Kardex',
      route: '/catalogo',
      accent: '#017e84',
      icon: 'catalog',
    },
    {
      label: 'Pedidos de Compra',
      subtitle: 'Proveedores y reposición',
      route: '/compras',
      accent: '#1d4ed8',
      icon: 'purchases',
    },
    {
      label: 'Pedidos de Venta',
      subtitle: 'Facturación y cuenta corriente',
      route: '/ventas',
      accent: '#047857',
      icon: 'sales',
    },
    {
      label: 'Mostrador POS',
      subtitle: 'Venta rápida, vuelto y ticket 1 clic',
      route: '/mostrador',
      accent: '#059669',
      icon: 'pos',
    },
    {
      label: 'Logística y Depósito',
      subtitle: 'Picking, hoja de ruta e inventario',
      route: '/logistica',
      accent: '#c2410c',
      icon: 'logistics',
    },
    {
      label: 'Agenda y Vencimientos',
      subtitle: 'Cheques, pagos y recordatorios',
      route: '/agenda',
      accent: '#9333ea',
      icon: 'agenda',
    },
    {
      label: 'Contactos y Ctas. Ctes.',
      subtitle: 'Extractos 360°, FIFO y devoluciones',
      route: '/contactos',
      accent: '#0284c7',
      icon: 'contacts',
    },
    {
      label: 'Promos y Ofertas',
      subtitle: 'Descuentos temporales y bulto',
      route: '/promociones',
      accent: '#b45309',
      icon: 'promos',
    },
    {
      label: 'Cajas y Gastos',
      subtitle: 'Efectivo, cuentas y egresos',
      route: '/cajas',
      accent: '#0f766e',
      icon: 'cash',
    },
    {
      label: 'Informes Gerenciales',
      subtitle: 'Rentabilidad, márgenes y saldos',
      route: '/informes',
      accent: '#4338ca',
      icon: 'reports',
    },
    {
      label: 'Ajustes del Sistema',
      subtitle: 'Comprobantes, ARCA y respaldos',
      route: '/ajustes',
      accent: '#475569',
      icon: 'settings',
    },
  ];

  private retryTimer: ReturnType<typeof setTimeout> | null = null;
  private retryCount = 0;
  private readonly maxAutoRetries = 12;

  constructor() {
    this.destroyRef.onDestroy(() => this.clearRetryTimer());
  }

  ngOnInit(): void {
    this.checkApiConnection();
  }

  @HostListener('document:click')
  onDocumentClick(): void {
    if (this.appMenuOpen()) {
      this.appMenuOpen.set(false);
    }
  }

  toggleAppMenu(event: MouseEvent): void {
    event.stopPropagation();
    this.appMenuOpen.update((v) => !v);
  }

  closeAppMenu(): void {
    this.appMenuOpen.set(false);
  }

  checkApiConnection(): void {
    this.clearRetryTimer();
    if (this.apiState() === 'offline') {
      this.apiState.set('waking');
      this.retryCount = 0;
    }

    this.systemApi.getOverview().subscribe({
      next: () => {
        this.retryCount = 0;
        this.apiState.set('online');
      },
      error: () => {
        if (this.retryCount < this.maxAutoRetries) {
          this.retryCount += 1;
          this.apiState.set('waking');
          this.retryTimer = setTimeout(() => this.checkApiConnection(), 5000);
        } else {
          this.apiState.set('offline');
        }
      },
    });
  }

  onLogout(): void {
    this.closeAppMenu();
    this.auth.logout(true);
  }

  private clearRetryTimer(): void {
    if (this.retryTimer !== null) {
      clearTimeout(this.retryTimer);
      this.retryTimer = null;
    }
  }
}
