import { Routes } from '@angular/router';
import { authGuard, guestGuard } from './core/auth/auth.guard';

export const routes: Routes = [
  {
    path: 'login',
    loadComponent: () =>
      import('./features/auth/login.component').then((m) => m.LoginComponent),
    canActivate: [guestGuard],
  },
  {
    path: '',
    loadComponent: () =>
      import('./features/dashboard/dashboard.component').then((m) => m.DashboardComponent),
    canActivate: [authGuard],
  },
  {
    path: 'catalogo',
    loadComponent: () =>
      import('./features/catalog/catalog.component').then((m) => m.CatalogComponent),
    canActivate: [authGuard],
  },
  {
    path: 'compras',
    loadComponent: () =>
      import('./features/purchases/purchases.component').then((m) => m.PurchasesComponent),
    canActivate: [authGuard],
  },
  {
    path: 'ventas',
    loadComponent: () =>
      import('./features/sales/sales.component').then((m) => m.SalesComponent),
    canActivate: [authGuard],
  },
  {
    path: 'mostrador',
    loadComponent: () =>
      import('./features/pos/pos.component').then((m) => m.PosComponent),
    canActivate: [authGuard],
  },
  {
    path: 'logistica',
    loadComponent: () =>
      import('./features/logistics/logistics.component').then((m) => m.LogisticsComponent),
    canActivate: [authGuard],
  },
  {
    path: 'agenda',
    loadComponent: () =>
      import('./features/agenda/agenda.component').then((m) => m.AgendaComponent),
    canActivate: [authGuard],
  },
  {
    path: 'contactos',
    loadComponent: () =>
      import('./features/contacts/contacts.component').then((m) => m.ContactsComponent),
    canActivate: [authGuard],
  },
  {
    path: 'promociones',
    loadComponent: () =>
      import('./features/promotions/promotions.component').then((m) => m.PromotionsComponent),
    canActivate: [authGuard],
  },
  {
    path: 'cajas',
    loadComponent: () =>
      import('./features/cash/cash.component').then((m) => m.CashComponent),
    canActivate: [authGuard],
  },
  {
    path: 'informes',
    loadComponent: () =>
      import('./features/reports/reports.component').then((m) => m.ReportsComponent),
    canActivate: [authGuard],
  },
  {
    path: 'ajustes',
    loadComponent: () =>
      import('./features/settings/settings.component').then((m) => m.SettingsComponent),
    canActivate: [authGuard],
  },
  {
    path: 'fiscal',
    loadComponent: () =>
      import('./features/settings/settings.component').then((m) => m.SettingsComponent),
    canActivate: [authGuard],
    data: { tab: 'fiscal' },
  },
  {
    path: 'usuarios',
    loadComponent: () =>
      import('./features/settings/settings.component').then((m) => m.SettingsComponent),
    canActivate: [authGuard],
    data: { tab: 'usuarios' },
  },
  {
    path: '**',
    redirectTo: '',
  },
];
