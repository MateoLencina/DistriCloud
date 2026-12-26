import { Routes } from '@angular/router';
import { adminGuard, authGuard, guestGuard } from './core/auth/auth.guard';
import { LoginComponent } from './features/auth/login.component';
import { CashComponent } from './features/cash/cash.component';
import { CatalogComponent } from './features/catalog/catalog.component';
import { DashboardComponent } from './features/dashboard/dashboard.component';
import { PurchasesComponent } from './features/purchases/purchases.component';
import { ReportsComponent } from './features/reports/reports.component';
import { SalesComponent } from './features/sales/sales.component';
import { UsersComponent } from './features/users/users.component';

export const routes: Routes = [
  {
    path: 'login',
    component: LoginComponent,
    canActivate: [guestGuard],
  },
  {
    path: '',
    component: DashboardComponent,
    canActivate: [authGuard],
  },
  {
    path: 'catalogo',
    component: CatalogComponent,
    canActivate: [authGuard],
  },
  {
    path: 'compras',
    component: PurchasesComponent,
    canActivate: [authGuard],
  },
  {
    path: 'ventas',
    component: SalesComponent,
    canActivate: [authGuard],
  },
  {
    path: 'cajas',
    component: CashComponent,
    canActivate: [authGuard],
  },
  {
    path: 'informes',
    component: ReportsComponent,
    canActivate: [authGuard],
  },
  {
    path: 'usuarios',
    component: UsersComponent,
    canActivate: [adminGuard],
  },
  {
    path: '**',
    redirectTo: '',
  },
];
