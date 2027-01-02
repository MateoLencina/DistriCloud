import { roundCommercialSalePrice } from '../purchases/purchases.models';
import { SaleOrder } from '../sales/sales.models';

export interface PriceList {
  id: string;
  name: string;
  adjustment_percent: string;
  round_commercial: boolean;
  is_active: boolean;
  notes: string | null;
  assigned_customers_count: number;
  created_at: string;
}

export interface CreatePriceListRequest {
  name: string;
  adjustment_percent: number;
  round_commercial: boolean;
  is_active: boolean;
  notes?: string | null;
}

export type UpdatePriceListRequest = CreatePriceListRequest;

export function computePriceListUnitPrice(
  baseSalePrice: number,
  priceList: PriceList | null | undefined,
): number {
  const safeBase = Number.isFinite(baseSalePrice) && baseSalePrice > 0 ? baseSalePrice : 0;
  if (!priceList || !priceList.is_active || safeBase <= 0) {
    return safeBase;
  }
  const pct = Number(priceList.adjustment_percent) || 0;
  if (pct === 0) {
    return safeBase;
  }
  const raw = Math.round((safeBase * (1 + pct / 100) + Number.EPSILON) * 100) / 100;
  if (raw <= 0) {
    return 0;
  }
  return priceList.round_commercial ? roundCommercialSalePrice(raw) : raw;
}

export interface PosCheckoutLineRequest {
  product_id: string;
  quantity: number;
  unit_price: number;
  discount_percent: number;
}

export interface PosCheckoutRequest {
  customer_id?: string | null;
  lines: PosCheckoutLineRequest[];
  cash_account_id?: string | null;
  paid_amount?: number | null;
  tendered_amount?: number | null;
  global_discount_percent?: number;
  global_discount_amount?: number;
  force_comprobante_x?: boolean;
  notes?: string | null;
}

export interface PosCheckoutResponse {
  order: SaleOrder;
  collected_amount: string;
  tendered_amount: string;
  change_amount: string;
  cash_account_name: string | null;
}

export type AgendaItemKind = 'COLLECTION' | 'SUPPLIER_DUE' | 'CHECK' | 'TAX_SERVICE' | 'TASK';

export type AgendaUrgencyStatus = 'OVERDUE' | 'TODAY' | 'UPCOMING' | 'FUTURE' | 'COMPLETED';

export interface AgendaItem {
  id: string;
  title: string;
  kind: AgendaItemKind;
  due_date: string;
  urgency: AgendaUrgencyStatus;
  days_until_due: number;
  amount: string | null;
  customer_id: string | null;
  customer_name: string | null;
  supplier_id: string | null;
  supplier_name: string | null;
  notes: string | null;
  is_completed: boolean;
  completed_at: string | null;
  created_at: string;
}

export interface AgendaOverview {
  reference_day: string;
  overdue_count: number;
  today_count: number;
  upcoming_7d_count: number;
  completed_count: number;
  pending_total_amount: string;
  overdue_total_amount: string;
  items: AgendaItem[];
}

export interface CreateAgendaItemRequest {
  title: string;
  kind: AgendaItemKind;
  due_date: string;
  amount?: number | null;
  customer_id?: string | null;
  supplier_id?: string | null;
  notes?: string | null;
}

export type UpdateAgendaItemRequest = CreateAgendaItemRequest;

export function agendaKindLabel(kind: AgendaItemKind): string {
  switch (kind) {
    case 'CHECK':
      return 'Cheque / eCheq';
    case 'SUPPLIER_DUE':
      return 'Pago a Proveedor';
    case 'COLLECTION':
      return 'Cobranza a Cliente';
    case 'TAX_SERVICE':
      return 'Impuesto / Servicio';
    default:
      return 'Tarea / Recordatorio';
  }
}

export function agendaUrgencyLabel(item: AgendaItem): string {
  if (item.is_completed || item.urgency === 'COMPLETED') {
    return 'Completado';
  }
  if (item.days_until_due < 0) {
    const abs = Math.abs(item.days_until_due);
    return abs === 1 ? 'Venció ayer' : `Venció hace ${abs} d.`;
  }
  if (item.days_until_due === 0) {
    return 'Vence HOY';
  }
  if (item.days_until_due === 1) {
    return 'Vence mañana';
  }
  return `En ${item.days_until_due} d.`;
}
