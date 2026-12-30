export type CashAccountType =
  | 'CASH'
  | 'DIGITAL_WALLET'
  | 'BANK_ACCOUNT'
  | 'BANK_TRANSFER'
  | 'CHECKS'
  | 'CARD_POS'
  | 'SAVINGS_RESERVE'
  | 'CRYPTO'
  | 'OTHER';

export interface CashAccountTypeOption {
  value: Exclude<CashAccountType, 'BANK_TRANSFER'>;
  label: string;
  shortLabel: string;
  hint: string;
}

export const CASH_ACCOUNT_TYPE_OPTIONS: readonly CashAccountTypeOption[] = [
  {
    value: 'CASH',
    label: 'Efectivo / Caja física',
    shortLabel: 'Efectivo físico',
    hint: 'Mostrador, caja fuerte, efectivo en mano o repartidor',
  },
  {
    value: 'DIGITAL_WALLET',
    label: 'Billetera Virtual / Fintech',
    shortLabel: 'Billetera Virtual',
    hint: 'Mercado Pago, Ualá, Personal Pay, Naranja X, etc.',
  },
  {
    value: 'BANK_ACCOUNT',
    label: 'Cuenta Bancaria',
    shortLabel: 'Cuenta Bancaria',
    hint: 'Caja de ahorro o Cuenta corriente bancaria',
  },
  {
    value: 'CHECKS',
    label: 'Cheques / eCheqs en cartera',
    shortLabel: 'Cheques / eCheqs',
    hint: 'Valores de terceros a depositar o endosar',
  },
  {
    value: 'CARD_POS',
    label: 'Tarjetas / Posnet / QR a liquidar',
    shortLabel: 'Tarjetas / Posnet',
    hint: 'Saldos pendientes de acreditación de terminales de cobro',
  },
  {
    value: 'SAVINGS_RESERVE',
    label: 'Fondo de Reserva / Ahorro / Moneda Extranjera',
    shortLabel: 'Fondo de Reserva',
    hint: 'Reserva financiera, caja chica de respaldo o divisas',
  },
  {
    value: 'CRYPTO',
    label: 'Cripto / Stablecoins',
    shortLabel: 'Cripto / USDT',
    hint: 'USDT, USDC o billetera digital cripto',
  },
  {
    value: 'OTHER',
    label: 'Otra cuenta / Cuenta particular de socio',
    shortLabel: 'Otra cuenta',
    hint: 'Cuenta de socio u otra modalidad financiera',
  },
];

export function normalizeCashAccountType(
  raw: CashAccountType,
): Exclude<CashAccountType, 'BANK_TRANSFER'> {
  return raw === 'BANK_TRANSFER' ? 'BANK_ACCOUNT' : raw;
}

export function cashAccountTypeLabel(raw: CashAccountType): string {
  const norm = normalizeCashAccountType(raw);
  return CASH_ACCOUNT_TYPE_OPTIONS.find((o) => o.value === norm)?.label ?? 'Otra cuenta';
}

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
  details?: string | null;
  current_balance: string;
  is_active: boolean;
  has_movements?: boolean;
  created_at: string;
}

export interface SaveCashAccountRequest {
  name: string;
  account_type: CashAccountType;
  details?: string | null;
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
