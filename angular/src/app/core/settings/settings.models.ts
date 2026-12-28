import { OrderDeliveryStatus } from '../purchases/purchases.models';

export type PriceRoundingStep = 1 | 10 | 50 | 100;

export interface SystemSettings {
  id: string;
  company_name: string;
  company_phone: string | null;
  company_address: string | null;
  company_email: string | null;
  default_margin_percent: string;
  price_rounding_step: PriceRoundingStep;
  allow_negative_stock_delivery: boolean;
  default_min_stock_alert: number;
  default_order_initial_status: OrderDeliveryStatus;
  sale_order_prefix: string;
  purchase_order_prefix: string;
  hide_cancelled_orders_by_default: boolean;
  default_cash_account_id: string | null;
  updated_at: string;
}

export interface UpdateSystemSettingsRequest {
  company_name: string;
  company_phone: string | null;
  company_address: string | null;
  company_email: string | null;
  default_margin_percent: number;
  price_rounding_step: PriceRoundingStep;
  allow_negative_stock_delivery: boolean;
  default_min_stock_alert: number;
  default_order_initial_status: OrderDeliveryStatus;
  sale_order_prefix: string;
  purchase_order_prefix: string;
  hide_cancelled_orders_by_default: boolean;
  default_cash_account_id: string | null;
}

export interface AuditEvent {
  occurred_at: string;
  category: 'SALE' | 'PURCHASE' | 'CASH' | 'STOCK';
  title: string;
  detail: string;
  actor_name: string;
}

export function applyPriceRounding(rawPrice: number, step: number): number {
  if (!Number.isFinite(rawPrice) || rawPrice <= 0) {
    return 0;
  }
  if (step === 10 || step === 50 || step === 100) {
    return Math.round(rawPrice / step) * step;
  }
  return Math.round((rawPrice + Number.EPSILON) * 100) / 100;
}
