import { OrderDeliveryStatus, PaymentStatus } from '../purchases/purchases.models';

export type LogisticsTab = 'picking' | 'route' | 'inventory';

export interface PickingOrderAllocation {
  order_id: string;
  order_number: string;
  customer_name: string;
  quantity: number;
  delivery_status: OrderDeliveryStatus;
}

export interface PickingSheetItem {
  product_id: string;
  product_code: string;
  product_name: string;
  category_name: string;
  total_quantity: number;
  pending_deduction_quantity: number;
  current_stock: number;
  projected_remaining_stock: number;
  has_stock_shortage: boolean;
  shortage_quantity: number;
  allocations: PickingOrderAllocation[];
}

export interface PickingSheetResponse {
  generated_at: string;
  orders_count: number;
  distinct_products_count: number;
  total_units: number;
  shortage_products_count: number;
  order_numbers: string[];
  items: PickingSheetItem[];
}

export interface RouteStopItemPreview {
  product_code: string;
  product_name: string;
  quantity: number;
}

export interface RouteStop {
  order_id: string;
  order_number: string;
  created_at: string;
  delivery_status: OrderDeliveryStatus;
  payment_status: PaymentStatus;
  customer_id: string;
  customer_name: string;
  city: string;
  address: string | null;
  phone: string | null;
  notes: string | null;
  lines_count: number;
  total_units: number;
  order_total: string;
  paid_amount: string;
  amount_to_collect: string;
  customer_previous_balance: string;
  customer_total_account_balance: string;
  lines_preview: RouteStopItemPreview[];
}

export interface RouteCityGroup {
  city: string;
  stops_count: number;
  total_units: number;
  total_order_amount: string;
  total_to_collect: string;
  stops: RouteStop[];
}

export interface RouteSheetResponse {
  generated_at: string;
  orders_count: number;
  cities_count: number;
  total_units: number;
  total_order_amount: string;
  total_to_collect: string;
  undelivered_order_ids: string[];
  city_groups: RouteCityGroup[];
}

export interface PhysicalInventoryItemInput {
  product_id: string;
  counted_stock: number;
}

export interface ApplyPhysicalInventoryRequest {
  items: PhysicalInventoryItemInput[];
  notes?: string | null;
}

export interface PhysicalInventoryAppliedItem {
  product_id: string;
  product_code: string;
  product_name: string;
  previous_stock: number;
  counted_stock: number;
  quantity_delta: number;
  unit_cost: string;
  valuation_impact: string;
}

export interface ApplyPhysicalInventoryResponse {
  applied_at: string;
  submitted_count: number;
  adjusted_count: number;
  unchanged_count: number;
  net_units_delta: number;
  net_valuation_impact: string;
  notes: string;
  adjustments: PhysicalInventoryAppliedItem[];
}
