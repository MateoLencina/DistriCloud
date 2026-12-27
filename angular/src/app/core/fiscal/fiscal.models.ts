export type TaxCondition =
  | 'CONSUMIDOR_FINAL'
  | 'MONOTRIBUTO'
  | 'RESPONSABLE_INSCRIPTO'
  | 'EXENTO';

export type ArgentineInvoiceType = 'X' | 'FACTURA_A' | 'FACTURA_B' | 'FACTURA_C';

export interface FiscalProfile {
  id: string;
  is_fiscal_enabled: boolean;
  business_name: string | null;
  cuit: string | null;
  tax_condition: TaxCondition;
  point_of_sale: number;
  gross_income_number: string | null;
  fiscal_address: string | null;
  activity_start_date: string | null;
  updated_at: string;
}

export interface UpdateFiscalProfileRequest {
  is_fiscal_enabled: boolean;
  business_name: string | null;
  cuit: string | null;
  tax_condition: TaxCondition;
  point_of_sale: number;
  gross_income_number: string | null;
  fiscal_address: string | null;
  activity_start_date: string | null;
}

export function taxConditionLabel(cond: TaxCondition | null | undefined): string {
  if (!cond) {
    return 'Consumidor Final';
  }
  const labels: Record<TaxCondition, string> = {
    CONSUMIDOR_FINAL: 'Consumidor Final',
    MONOTRIBUTO: 'Responsable Monotributo',
    RESPONSABLE_INSCRIPTO: 'IVA Responsable Inscripto',
    EXENTO: 'IVA Sujeto Exento',
  };
  return labels[cond];
}
