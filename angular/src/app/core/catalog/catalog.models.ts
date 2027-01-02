export interface Category {
  id: string;
  name: string;
  parent_id?: string | null;
  parent_name?: string | null;
  full_name?: string;
  created_at: string;
}

export interface CreateCategoryRequest {
  name: string;
  parent_id?: string | null;
}

export type ProductExportField =
  | 'code'
  | 'name'
  | 'full_category'
  | 'category'
  | 'subcategory'
  | 'current_stock'
  | 'cost_price_1'
  | 'cost_price_2'
  | 'margin_percent'
  | 'sale_price'
  | 'vat_rate';

export interface Product {
  id: string;
  code: string;
  name: string;
  category_id: string | null;
  category_name: string;
  current_stock: number;
  cost_price_1: string;
  cost_price_2: string | null;
  margin_percent: string;
  suggested_sale_price: string;
  sale_price: string;
  vat_rate?: string;
  is_active: boolean;
  created_at: string;
}

export interface CreateProductRequest {
  name: string;
  code: string | null;
  category_id: string | null;
  initial_stock: number;
  cost_price_1: number;
  cost_price_2: number | null;
  margin_percent: number;
  sale_price: number;
  vat_rate?: number;
}

export interface UpdateProductRequest {
  name: string;
  code: string | null;
  category_id: string | null;
  cost_price_1: number;
  cost_price_2: number | null;
  margin_percent: number;
  sale_price: number;
  vat_rate?: number;
  is_active: boolean;
}

export interface AdjustStockRequest {
  quantity_delta: number;
  notes: string | null;
}

export interface StockMovement {
  id: string;
  product_id: string;
  movement_type:
    | 'PURCHASE_DELIVERY'
    | 'SALE_DELIVERY'
    | 'SALE_RETURN'
    | 'PURCHASE_RETURN'
    | 'MANUAL_ADJUSTMENT';
  quantity_delta: number;
  resulting_stock: number;
  created_by_id: string;
  notes: string | null;
  occurred_at: string;
}

export interface BatchDeleteProductsResult {
  deleted_count: number;
  skipped_in_use: string[];
}

export interface ImportProductsFileRequest {
  filename: string;
  content_base64: string;
  update_existing: boolean;
}

export interface ImportProductsResult {
  created_count: number;
  updated_count: number;
  categories_created_count: number;
  warnings: string[];
}

export type MassPriceUpdateTarget = 'SALE_PRICE' | 'COST_1_AND_SALE' | 'COST_2';

export interface MassPriceUpdateRequest {
  target: MassPriceUpdateTarget;
  percentage: number;
  category_id?: string | null;
  product_ids?: string[] | null;
  round_commercial: boolean;
  dry_run: boolean;
}

export interface MassPriceUpdatePreviewItem {
  product_id: string;
  product_code: string;
  product_name: string;
  category_name: string;
  previous_cost_1: string;
  new_cost_1: string;
  previous_cost_2: string | null;
  new_cost_2: string | null;
  previous_sale_price: string;
  new_sale_price: string;
}

export interface MassPriceUpdateResponse {
  dry_run: boolean;
  target: MassPriceUpdateTarget;
  percentage: string;
  round_commercial: boolean;
  matched_count: number;
  updated_count: number;
  items: MassPriceUpdatePreviewItem[];
}

export function calculateSuggestedSalePrice(costPrice1: number, marginPercent: number): number {
  const safeCost = Number.isFinite(costPrice1) && costPrice1 >= 0 ? costPrice1 : 0;
  const safeMargin = Number.isFinite(marginPercent) && marginPercent >= 0 ? marginPercent : 0;
  if (safeMargin >= 100) {
    return safeCost;
  }
  const divisor = 1 - safeMargin / 100;
  if (divisor <= 0) {
    return safeCost;
  }
  const raw = safeCost / divisor;
  return Math.round((raw + Number.EPSILON) * 100) / 100;
}

export function calculateMarginOnSale(costPrice1: number, salePrice: number): number {
  const safeSale = Number.isFinite(salePrice) && salePrice > 0 ? salePrice : 0;
  if (safeSale <= 0) {
    return 0;
  }
  const safeCost = Number.isFinite(costPrice1) && costPrice1 >= 0 ? costPrice1 : 0;
  const raw = ((safeSale - safeCost) / safeSale) * 100;
  return Math.round((raw + Number.EPSILON) * 100) / 100;
}
