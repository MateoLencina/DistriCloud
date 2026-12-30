import { ArgentineInvoiceType, TaxCondition } from '../fiscal/fiscal.models';

export type OrderDeliveryStatus = 'DRAFT' | 'CONFIRMED' | 'DELIVERED' | 'CANCELLED';
export type PaymentStatus = 'PENDING' | 'PARTIAL' | 'PAID';
export type OrderGroupBy = 'NONE' | 'COUNTERPARTY' | 'DATE' | 'DELIVERY_STATUS' | 'PAYMENT_STATUS';
export type CatalogCostTarget = 'NONE' | 'COST_1' | 'COST_2';

export function roundCommercialSalePrice(value: number): number {
  const clean = Math.round((Number(value) + Number.EPSILON) * 100) / 100;
  if (clean <= 0) {
    return 0;
  }
  const wholePesos = Math.round(clean);
  const hundredsBase = Math.floor(wholePesos / 100) * 100;
  const rem = wholePesos % 100;
  let rounded: number;
  if (rem <= 15) {
    rounded = hundredsBase;
  } else if (rem >= 65) {
    rounded = hundredsBase + 100;
  } else {
    rounded = hundredsBase + 50;
  }
  return rounded === 0 ? clean : rounded;
}

export interface Supplier {
  id: string;
  name: string;
  city?: string | null;
  tax_id?: string | null;
  tax_condition?: TaxCondition | null;
  created_at: string;
}

export interface PurchaseOrderLine {
  id: string;
  product_id: string;
  product_code: string;
  product_name: string;
  quantity: number;
  unit_cost: string;
  discount_percent: string;
  vat_rate?: string;
  line_total: string;
}

export interface PurchaseOrder {
  id: string;
  order_number: string;
  invoice_type?: ArgentineInvoiceType;
  supplier_id: string;
  supplier_name: string;
  supplier_tax_id?: string | null;
  supplier_tax_condition?: TaxCondition | null;
  delivery_status: OrderDeliveryStatus;
  payment_status: PaymentStatus;
  subtotal_amount: string;
  global_discount_percent: string;
  global_discount_amount: string;
  discount_amount: string;
  net_amount?: string;
  vat_amount?: string;
  total_amount: string;
  paid_amount: string;
  remaining_amount: string;
  notes: string | null;
  created_by_id: string;
  created_at: string;
  delivered_at: string | null;
  lines: PurchaseOrderLine[];
}

export interface CreatePurchaseOrderLineRequest {
  product_id: string;
  quantity: number;
  unit_cost: number;
  discount_percent: number;
}

export interface CreatePurchaseOrderRequest {
  supplier_id: string;
  lines: CreatePurchaseOrderLineRequest[];
  initial_status?: OrderDeliveryStatus;
  invoice_type?: ArgentineInvoiceType;
  global_discount_percent: number;
  global_discount_amount: number;
  notes: string | null;
  update_product_costs: boolean;
  cost_update_target?: CatalogCostTarget;
  recalculate_sale_prices: boolean;
}

export interface UpdatePurchaseOrderRequest {
  supplier_id: string;
  lines: CreatePurchaseOrderLineRequest[];
  invoice_type?: ArgentineInvoiceType;
  global_discount_percent: number;
  global_discount_amount: number;
  notes: string | null;
  update_product_costs: boolean;
  cost_update_target?: CatalogCostTarget;
  recalculate_sale_prices: boolean;
}

export interface RegisterPurchasePaymentRequest {
  cash_account_id: string;
  amount: number;
  description: string | null;
}

export interface PurchaseOrderFilters {
  supplierId?: string;
  deliveryStatus?: OrderDeliveryStatus;
  excludeCancelled?: boolean;
  paymentStatus?: PaymentStatus;
  startDate?: string;
  endDate?: string;
  search?: string;
}

export interface BatchPurchaseOperationResult {
  processed_count: number;
  orders: PurchaseOrder[];
}

export interface BatchDeletePurchaseOrdersResult {
  deleted_count: number;
  skipped: string[];
}
