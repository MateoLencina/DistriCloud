import { OrderDeliveryStatus } from '../purchases/purchases.models';

export type PriceRoundingStep = 1 | 10 | 50 | 100;

export type InvoiceTemplatePreset =
  | 'MINIMAL_PAPER'
  | 'CLASSIC_ODOO'
  | 'COMPACT_WHOLESALE'
  | 'MODERN_BRAND'
  | 'THERMAL_80MM';

export type LogoSize = 'SMALL' | 'MEDIUM' | 'LARGE';
export type HeaderAlignment = 'LEFT' | 'CENTER' | 'RIGHT';
export type FontScale = 'COMPACT' | 'NORMAL' | 'LARGE';
export type TableBorderStyle = 'FULL_GRID' | 'HORIZONTAL' | 'MINIMAL';
export type PaperFormat = 'A4' | 'A5' | 'THERMAL_80MM';

export interface InvoiceColumnsConfig {
  show_code: boolean;
  show_quantity: boolean;
  show_description: boolean;
  show_unit_price: boolean;
  show_discount: boolean;
  show_vat: boolean;
  show_subtotal: boolean;
}

export interface InvoiceDesignSettings {
  template_preset: InvoiceTemplatePreset;
  logo_data_url: string | null;
  logo_size: LogoSize;
  header_alignment: HeaderAlignment;
  accent_color: string;
  font_scale: FontScale;
  table_border_style: TableBorderStyle;
  paper_format: PaperFormat;
  show_party_details: boolean;
  show_account_balance: boolean;
  show_signature_box: boolean;
  show_payment_details: boolean;
  payment_details_text: string | null;
  show_notes: boolean;
  show_footer_legend: boolean;
  footer_legend_text: string;
  sale_columns: InvoiceColumnsConfig;
  purchase_columns: InvoiceColumnsConfig;
}

export const DEFAULT_FOOTER_LEGEND =
  'Controlar la mercadería al momento de la entrega. Documento válido según régimen aplicable.';

export function createDefaultColumns(): InvoiceColumnsConfig {
  return {
    show_code: true,
    show_quantity: true,
    show_description: true,
    show_unit_price: true,
    show_discount: true,
    show_vat: false,
    show_subtotal: true,
  };
}

export function createDefaultInvoiceDesign(): InvoiceDesignSettings {
  return {
    template_preset: 'MINIMAL_PAPER',
    logo_data_url: null,
    logo_size: 'MEDIUM',
    header_alignment: 'LEFT',
    accent_color: '#5c3d59',
    font_scale: 'NORMAL',
    table_border_style: 'HORIZONTAL',
    paper_format: 'A4',
    show_party_details: false,
    show_account_balance: false,
    show_signature_box: false,
    show_payment_details: false,
    payment_details_text: null,
    show_notes: false,
    show_footer_legend: false,
    footer_legend_text: DEFAULT_FOOTER_LEGEND,
    sale_columns: createDefaultColumns(),
    purchase_columns: createDefaultColumns(),
  };
}

export function buildInvoicePreset(
  preset: InvoiceTemplatePreset,
  current: InvoiceDesignSettings,
): InvoiceDesignSettings {
  const base: InvoiceDesignSettings = {
    ...current,
    template_preset: preset,
    sale_columns: { ...current.sale_columns },
    purchase_columns: { ...current.purchase_columns },
  };

  if (preset === 'MINIMAL_PAPER') {
    return {
      ...base,
      accent_color: '#5c3d59',
      font_scale: 'NORMAL',
      table_border_style: 'HORIZONTAL',
      paper_format: 'A4',
      show_party_details: false,
      show_account_balance: false,
      show_signature_box: false,
      show_payment_details: false,
      show_notes: false,
      show_footer_legend: false,
      sale_columns: {
        show_code: true,
        show_description: true,
        show_quantity: true,
        show_unit_price: true,
        show_discount: false,
        show_vat: false,
        show_subtotal: true,
      },
      purchase_columns: {
        show_code: true,
        show_description: true,
        show_quantity: true,
        show_unit_price: true,
        show_discount: false,
        show_vat: false,
        show_subtotal: true,
      },
    };
  }

  if (preset === 'CLASSIC_ODOO') {
    return {
      ...base,
      logo_size: 'MEDIUM',
      header_alignment: 'LEFT',
      accent_color: '#5c3d59',
      font_scale: 'NORMAL',
      table_border_style: 'HORIZONTAL',
      paper_format: 'A4',
      show_party_details: true,
      show_account_balance: true,
      show_signature_box: true,
      sale_columns: createDefaultColumns(),
      purchase_columns: createDefaultColumns(),
    };
  }

  if (preset === 'COMPACT_WHOLESALE') {
    return {
      ...base,
      logo_size: 'SMALL',
      header_alignment: 'LEFT',
      accent_color: '#0f172a',
      font_scale: 'COMPACT',
      table_border_style: 'FULL_GRID',
      paper_format: 'A5',
      show_party_details: true,
      show_account_balance: true,
      show_signature_box: true,
      sale_columns: {
        ...createDefaultColumns(),
        show_discount: false,
      },
      purchase_columns: {
        ...createDefaultColumns(),
        show_discount: false,
      },
    };
  }

  if (preset === 'MODERN_BRAND') {
    return {
      ...base,
      logo_size: 'LARGE',
      header_alignment: 'CENTER',
      accent_color: '#017e84',
      font_scale: 'NORMAL',
      table_border_style: 'MINIMAL',
      paper_format: 'A4',
      show_party_details: true,
      show_account_balance: true,
      show_signature_box: true,
      show_payment_details: true,
      payment_details_text:
        base.payment_details_text || 'Alias: tu.negocio.mp | CBU: 0000000000000000000000',
      sale_columns: createDefaultColumns(),
      purchase_columns: createDefaultColumns(),
    };
  }

  // THERMAL_80MM
  const thermalCols: InvoiceColumnsConfig = {
    show_code: false,
    show_quantity: true,
    show_description: true,
    show_unit_price: true,
    show_discount: false,
    show_vat: false,
    show_subtotal: true,
  };
  return {
    ...base,
    logo_size: 'SMALL',
    header_alignment: 'CENTER',
    accent_color: '#1e293b',
    font_scale: 'COMPACT',
    table_border_style: 'MINIMAL',
    paper_format: 'THERMAL_80MM',
    show_party_details: true,
    show_account_balance: true,
    show_signature_box: false,
    sale_columns: { ...thermalCols },
    purchase_columns: { ...thermalCols },
  };
}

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
  show_order_margin_preview?: boolean;
  default_cash_account_id: string | null;
  invoice_design?: InvoiceDesignSettings;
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
  show_order_margin_preview?: boolean;
  default_cash_account_id: string | null;
  invoice_design?: InvoiceDesignSettings;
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
