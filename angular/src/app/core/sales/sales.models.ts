import { ArgentineInvoiceType, TaxCondition } from '../fiscal/fiscal.models';
import { OrderDeliveryStatus, PaymentStatus } from '../purchases/purchases.models';

export interface Customer {
  id: string;
  name: string;
  city?: string | null;
  address: string | null;
  phone: string | null;
  email: string | null;
  tax_id?: string | null;
  tax_condition?: TaxCondition | null;
  price_list_id?: string | null;
  price_list_name?: string | null;
  pending_balance: string;
  created_at: string;
}

export interface CreateCustomerRequest {
  name: string;
  city?: string | null;
  address: string | null;
  phone: string | null;
  email: string | null;
  tax_id?: string | null;
  tax_condition?: TaxCondition | null;
  price_list_id?: string | null;
}

export interface ImportPartiesRequest {
  filename: string;
  content_base64: string;
  update_existing: boolean;
}

export interface ImportPartiesResult {
  created_count: number;
  updated_count: number;
  skipped_count: number;
  warnings: string[];
}

export interface SaleOrderLine {
  id: string;
  product_id: string | null;
  product_code: string;
  product_name: string;
  description?: string | null;
  is_promo_line?: boolean;
  quantity: number;
  unit_price: string;
  discount_percent: string;
  unit_cost_snapshot: string;
  vat_rate?: string;
  line_total: string;
}

export interface SaleOrder {
  id: string;
  order_number: string;
  invoice_type?: ArgentineInvoiceType;
  fiscal_voucher_number?: number | null;
  cae?: string | null;
  cae_due_date?: string | null;
  arca_qr_url?: string | null;
  customer_id: string;
  customer_name: string;
  customer_tax_id?: string | null;
  customer_tax_condition?: TaxCondition | null;
  delivery_status: OrderDeliveryStatus;
  payment_status: PaymentStatus;
  subtotal_amount: string;
  global_discount_percent: string;
  global_discount_amount: string;
  discount_amount: string;
  net_amount?: string;
  vat_amount?: string;
  total_amount: string;
  margin_percent?: string;
  paid_amount: string;
  remaining_amount: string;
  notes: string | null;
  created_by_id: string;
  created_at: string;
  delivered_at: string | null;
  lines: SaleOrderLine[];
}

export interface CreateSaleOrderLineRequest {
  product_id: string | null;
  quantity: number;
  unit_price: number;
  discount_percent: number;
  description?: string | null;
  is_promo_line?: boolean;
}

export interface CreateSaleOrderRequest {
  customer_id: string;
  lines: CreateSaleOrderLineRequest[];
  initial_status?: OrderDeliveryStatus;
  force_comprobante_x?: boolean;
  global_discount_percent: number;
  global_discount_amount: number;
  notes: string | null;
}

export interface UpdateSaleOrderRequest {
  customer_id: string;
  lines: CreateSaleOrderLineRequest[];
  force_comprobante_x?: boolean;
  global_discount_percent: number;
  global_discount_amount: number;
  notes: string | null;
}

export interface RegisterSalePaymentRequest {
  cash_account_id: string;
  amount: number;
  description: string | null;
}

export interface SaleOrderFilters {
  customerId?: string;
  deliveryStatus?: OrderDeliveryStatus;
  excludeCancelled?: boolean;
  paymentStatus?: PaymentStatus;
  startDate?: string;
  endDate?: string;
  search?: string;
}

export interface BatchSaleOperationResult {
  processed_count: number;
  orders: SaleOrder[];
}

export interface BatchDeleteOrdersResult {
  deleted_count: number;
  skipped: string[];
}

export function computeNetLineTotal(
  unitAmount: number,
  quantity: number,
  discountPercent: number,
): number {
  const qty = Math.max(0, Number(quantity) || 0);
  const price = Math.max(0, Number(unitAmount) || 0);
  const pct = Math.min(100, Math.max(0, Number(discountPercent) || 0));
  const raw = qty * price * (1 - pct / 100);
  return Math.round((raw + Number.EPSILON) * 100) / 100;
}
