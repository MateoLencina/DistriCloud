import { TaxCondition } from '../fiscal/fiscal.models';
import { OrderDeliveryStatus, PaymentStatus } from '../purchases/purchases.models';

export type PartyKind = 'CUSTOMER' | 'SUPPLIER';
export type OrderKind = 'SALE' | 'PURCHASE';
export type CreditSettlementMode = 'ACCOUNT_CREDIT' | 'CASH_REFUND';
export type StatementEntryKind = 'ORDER' | 'PAYMENT' | 'CREDIT_NOTE' | 'REFUND' | 'ADVANCE';

export interface AccountDirectoryItem {
  party_id: string;
  party_type: PartyKind;
  name: string;
  city: string | null;
  address: string | null;
  phone: string | null;
  email: string | null;
  tax_id: string | null;
  tax_condition: TaxCondition | null;
  orders_count: number;
  open_orders_count: number;
  total_billed: string;
  total_paid: string;
  total_credited: string;
  pending_debt: string;
  credit_in_favor: string;
  net_balance: string;
  last_activity_at: string | null;
}

export interface AccountsDirectoryOverview {
  total_receivable: string;
  total_payable: string;
  customers_with_debt_count: number;
  suppliers_with_debt_count: number;
  credit_notes_count: number;
  items: AccountDirectoryItem[];
}

export interface OpenOrderLinePreview {
  product_id: string;
  product_code: string;
  product_name: string;
  quantity: number;
  unit_amount: string;
}

export interface ImportContactsFileRequest {
  filename: string;
  content_base64: string;
  default_party_type: PartyKind;
  update_existing: boolean;
}

export interface ImportContactsResult {
  customers_created: number;
  customers_updated: number;
  suppliers_created: number;
  suppliers_updated: number;
  skipped_count: number;
  warnings: string[];
}

export interface OpenOrderBalance {
  order_id: string;
  order_number: string;
  created_at: string;
  delivery_status: OrderDeliveryStatus;
  payment_status: PaymentStatus;
  total_amount: string;
  paid_amount: string;
  remaining_amount: string;
  lines: OpenOrderLinePreview[];
}

export interface StatementEntry {
  occurred_at: string;
  entry_type: StatementEntryKind;
  reference: string;
  description: string;
  debit: string;
  credit: string;
  running_balance: string;
}

export interface AccountStatement {
  company_name: string;
  party_id: string;
  party_type: PartyKind;
  party_name: string;
  tax_id: string | null;
  tax_condition: TaxCondition | null;
  city: string | null;
  address: string | null;
  phone: string | null;
  email: string | null;
  start_date: string | null;
  end_date: string | null;
  opening_balance: string;
  total_debit: string;
  total_credit: string;
  closing_balance: string;
  orders_count: number;
  open_orders_count: number;
  recent_orders: OpenOrderBalance[];
  entries: StatementEntry[];
}

export interface FifoAccountPaymentRequest {
  cash_account_id: string;
  amount: number;
  description: string | null;
}

export interface FifoAllocationItem {
  order_id: string;
  order_number: string;
  applied_amount: string;
  remaining_after: string;
  payment_status_after: PaymentStatus;
}

export interface FifoPaymentResult {
  party_id: string;
  party_type: PartyKind;
  party_name: string;
  total_amount: string;
  applied_to_orders_amount: string;
  advance_credit_amount: string;
  allocations: FifoAllocationItem[];
}

export interface CreateCreditNoteLineRequest {
  product_id: string;
  quantity: number;
  unit_amount: number;
}

export interface CreateCreditNoteRequest {
  order_type: OrderKind;
  customer_id: string | null;
  supplier_id: string | null;
  sale_order_id: string | null;
  purchase_order_id: string | null;
  settlement_mode: CreditSettlementMode;
  cash_account_id: string | null;
  restock_items: boolean;
  reason: string | null;
  lines: CreateCreditNoteLineRequest[];
}

export interface CreditNoteLine {
  id: string;
  product_id: string;
  product_code: string;
  product_name: string;
  quantity: number;
  unit_amount: string;
  line_total: string;
}

export interface CreditNote {
  id: string;
  credit_note_number: string;
  order_type: OrderKind;
  customer_id: string | null;
  supplier_id: string | null;
  party_name: string;
  sale_order_id: string | null;
  purchase_order_id: string | null;
  related_order_number: string | null;
  settlement_mode: CreditSettlementMode;
  restock_items: boolean;
  total_amount: string;
  applied_to_debt_amount: string;
  cash_refund_amount: string;
  unapplied_credit_amount: string;
  reason: string | null;
  created_at: string;
  lines: CreditNoteLine[];
}

export function buildWhatsAppStatementSummary(stmt: AccountStatement): string {
  const fmt = (val: string | number) =>
    new Intl.NumberFormat('es-AR', {
      style: 'currency',
      currency: 'ARS',
      minimumFractionDigits: 2,
    }).format(Number(val));

  const closing = Number(stmt.closing_balance);
  const statusLine =
    closing > 0
      ? `Saldo pendiente actual: *${fmt(closing)}*`
      : closing < 0
        ? `Saldo a favor: *${fmt(Math.abs(closing))}*`
        : 'Estado de cuenta: *Al día ($0,00)*';

  const openOrders = stmt.recent_orders.filter((o) => Number(o.remaining_amount) > 0);
  const linesText =
    openOrders.length > 0
      ? [
          '',
          'Comprobantes pendientes:',
          ...openOrders
            .slice(0, 8)
            .map(
              (o) =>
                `• ${o.order_number} (${o.created_at.slice(0, 10)}): resta ${fmt(o.remaining_amount)}`,
            ),
        ].join('\n')
      : '';

  return [
    `*${stmt.company_name} — Resumen de Cuenta Corriente*`,
    `Contacto: *${stmt.party_name}*`,
    statusLine,
    linesText,
  ]
    .filter(Boolean)
    .join('\n');
}
