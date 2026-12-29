export type CashAccountType = 'CASH' | 'BANK_TRANSFER' | 'DIGITAL_WALLET';

export type CashMovementType =
  | 'MANUAL_INCOME'
  | 'CUSTOMER_PAYMENT'
  | 'SUPPLIER_PAYMENT'
  | 'CUSTOMER_REFUND'
  | 'SUPPLIER_REFUND'
  | 'OPERATING_EXPENSE'
  | 'INTERNAL_TRANSFER_IN'
  | 'INTERNAL_TRANSFER_OUT';

export interface CashAccount {
  id: string;
  name: string;
  account_type: CashAccountType;
  current_balance: string;
  is_active: boolean;
  created_at: string;
}

export interface ExpenseCategory {
  id: string;
  name: string;
  created_at: string;
}

export interface CashMovement {
  id: string;
  cash_account_id: string;
  cash_account_name: string;
  movement_type: CashMovementType;
  is_inflow: boolean;
  amount: string;
  resulting_balance: string;
  expense_category_id: string | null;
  expense_category_name: string | null;
  purchase_order_id?: string | null;
  sale_order_id?: string | null;
  description: string | null;
  created_by_id: string;
  occurred_at: string;
}

export interface RegisterIncomeRequest {
  cash_account_id: string;
  amount: number;
  description: string | null;
}

export interface RegisterExpenseRequest {
  cash_account_id: string;
  expense_category_id: string;
  amount: number;
  description: string | null;
}

export interface TransferBetweenAccountsRequest {
  from_account_id: string;
  to_account_id: string;
  amount: number;
  description: string | null;
}
