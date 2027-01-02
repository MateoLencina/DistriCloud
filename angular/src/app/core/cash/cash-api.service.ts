import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  CashAccount,
  CashMovement,
  ExpenseCategory,
  RegisterExpenseRequest,
  RegisterIncomeRequest,
  SaveCashAccountRequest,
  TransferBetweenAccountsRequest,
} from './cash.models';

@Injectable({ providedIn: 'root' })
export class CashApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = environment.apiBaseUrl;

  listAccounts(): Observable<CashAccount[]> {
    return this.http.get<CashAccount[]>(`${this.baseUrl}/cash-accounts`);
  }

  createAccount(payload: SaveCashAccountRequest): Observable<CashAccount> {
    return this.http.post<CashAccount>(`${this.baseUrl}/cash-accounts`, payload);
  }

  updateAccount(accountId: string, payload: SaveCashAccountRequest): Observable<CashAccount> {
    return this.http.put<CashAccount>(`${this.baseUrl}/cash-accounts/${accountId}`, payload);
  }

  renameAccount(accountId: string, name: string): Observable<CashAccount> {
    return this.http.put<CashAccount>(`${this.baseUrl}/cash-accounts/${accountId}`, { name });
  }

  setAccountStatus(accountId: string, isActive: boolean): Observable<CashAccount> {
    return this.http.patch<CashAccount>(`${this.baseUrl}/cash-accounts/${accountId}/status`, {
      is_active: isActive,
    });
  }

  deleteAccount(accountId: string): Observable<void> {
    return this.http.delete<void>(`${this.baseUrl}/cash-accounts/${accountId}`);
  }

  listExpenseCategories(): Observable<ExpenseCategory[]> {
    return this.http.get<ExpenseCategory[]>(`${this.baseUrl}/expense-categories`);
  }

  createExpenseCategory(name: string): Observable<ExpenseCategory> {
    return this.http.post<ExpenseCategory>(`${this.baseUrl}/expense-categories`, { name });
  }

  deleteExpenseCategory(categoryId: string): Observable<void> {
    return this.http.delete<void>(`${this.baseUrl}/expense-categories/${categoryId}`);
  }

  registerIncome(payload: RegisterIncomeRequest): Observable<CashMovement> {
    return this.http.post<CashMovement>(`${this.baseUrl}/cash-movements/incomes`, payload);
  }

  registerExpense(payload: RegisterExpenseRequest): Observable<CashMovement> {
    return this.http.post<CashMovement>(`${this.baseUrl}/cash-movements/expenses`, payload);
  }

  transferBetweenAccounts(payload: TransferBetweenAccountsRequest): Observable<CashMovement[]> {
    return this.http.post<CashMovement[]>(`${this.baseUrl}/cash-movements/transfers`, payload);
  }

  listMovements(filters?: {
    cashAccountId?: string;
    expenseCategoryId?: string;
    expensesOnly?: boolean;
  }): Observable<CashMovement[]> {
    let params = new HttpParams();
    if (filters?.cashAccountId) {
      params = params.set('cash_account_id', filters.cashAccountId);
    }
    if (filters?.expenseCategoryId) {
      params = params.set('expense_category_id', filters.expenseCategoryId);
    }
    if (filters?.expensesOnly) {
      params = params.set('expenses_only', 'true');
    }
    return this.http.get<CashMovement[]>(`${this.baseUrl}/cash-movements`, { params });
  }

  deleteMovement(movementId: string): Observable<void> {
    return this.http.delete<void>(`${this.baseUrl}/cash-movements/${movementId}`);
  }
}
