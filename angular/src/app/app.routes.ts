import { Routes } from '@angular/router';
import { adminGuard, authGuard, guestGuard } from './core/auth/auth.guard';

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
    path: 'fiscal',
    loadComponent: () =>
      import('./features/fiscal/fiscal.component').then((m) => m.FiscalComponent),
    canActivate: [authGuard],
  },
  {
    path: 'usuarios',
    loadComponent: () =>
      import('./features/users/users.component').then((m) => m.UsersComponent),
    canActivate: [adminGuard],
  },
  {
    path: '**',
    redirectTo: '',
  },
];
