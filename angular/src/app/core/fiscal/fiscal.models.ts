export type TaxCondition =
  | 'CONSUMIDOR_FINAL'
  | 'MONOTRIBUTO'
  | 'RESPONSABLE_INSCRIPTO'
  | 'EXENTO';

export type ArgentineInvoiceType = 'X' | 'FACTURA_A' | 'FACTURA_B' | 'FACTURA_C';

export type ArcaEnvironment = 'DISABLED' | 'SIMULATION' | 'HOMOLOGATION' | 'PRODUCTION';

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
  arca_environment?: ArcaEnvironment;
  has_certificate?: boolean;
  has_private_key?: boolean;
  wsaa_token_valid?: boolean;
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
  arca_environment: ArcaEnvironment;
  certificate_pem?: string | null;
  private_key_pem?: string | null;
  clear_credentials?: boolean;
}

export interface GenerateCsrResponse {
  csr_pem: string;
  filename: string;
  private_key_saved: boolean;
}

export interface ArcaConnectionTestResult {
  ok: boolean;
  environment: ArcaEnvironment;
  message: string;
  token_expires_at: string | null;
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
