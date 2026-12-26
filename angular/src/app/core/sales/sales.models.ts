import { OrderDeliveryStatus, PaymentStatus } from '../purchases/purchases.models';

export interface Customer {
  id: string;
  name: string;
  address: string | null;
  phone: string | null;
  email: string | null;
  pending_balance: string;
  created_at: string;
}

export interface CreateCustomerRequest {
  name: string;
  address: string | null;
  phone: string | null;
  email: string | null;
}

export interface SaleOrderLine {
  id: string;
  product_id: string;
  product_code: string;
  product_name: string;
  quantity: number;
  unit_price: string;
  discount_percent: string;
  unit_cost_snapshot: string;
  line_total: string;
}

export interface SaleOrder {
  id: string;
  order_number: string;
  customer_id: string;
  customer_name: string;
  delivery_status: OrderDeliveryStatus;
  payment_status: PaymentStatus;
  subtotal_amount: string;
  global_discount_percent: string;
  global_discount_amount: string;
  discount_amount: string;
  total_amount: string;
  paid_amount: string;
  remaining_amount: string;
  notes: string | null;
  created_by_id: string;
  created_at: string;
  delivered_at: string | null;
  lines: SaleOrderLine[];
}

export interface CreateSaleOrderLineRequest {
  product_id: string;
  quantity: number;
  unit_price: number;
  discount_percent: number;
}

export interface CreateSaleOrderRequest {
  customer_id: string;
  lines: CreateSaleOrderLineRequest[];
  initial_status?: OrderDeliveryStatus;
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
