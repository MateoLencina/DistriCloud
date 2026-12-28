"""Entidades y reglas fiscales argentinas opcionales (CUIT Módulo 11, IVA, ARCA y QR)."""

import base64
import json
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from app.domain.entities.catalog import quantize_money
from app.domain.enums import ArcaEnvironment, ArgentineInvoiceType, TaxCondition
from app.domain.exceptions import BusinessRuleViolationError

ALLOWED_VAT_RATES: tuple[Decimal, ...] = (
    Decimal("0.00"),
    Decimal("10.50"),
    Decimal("21.00"),
    Decimal("27.00"),
)

_CUIT_WEIGHTS: tuple[int, ...] = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)


def validate_vat_rate(rate: Decimal) -> Decimal:
    """Valida que la alícuota de IVA sea una de las vigentes en Argentina (0, 10.5, 21, 27%)."""
    clean = quantize_money(Decimal(rate))
    if clean not in ALLOWED_VAT_RATES:
        raise BusinessRuleViolationError(
            "La alícuota de IVA debe ser 0%, 10.5%, 21% o 27%."
        )
    return clean


def normalize_and_validate_tax_id(
    raw_value: str | None,
    strict_cuit_only: bool = False,
) -> str | None:
    """Normaliza y valida CUIT/CUIL (11 dígitos con Módulo 11 ARCA) o DNI (7-8 dígitos)."""
    if raw_value is None:
        return None
    cleaned = raw_value.strip()
    if not cleaned:
        return None

    for ch in cleaned:
        if not (ch.isdigit() or ch in ("-", ".", " ")):
            raise BusinessRuleViolationError(
                "El CUIT/CUIL o DNI solo puede contener números y guiones."
            )

    digits = "".join(ch for ch in cleaned if ch.isdigit())
    if not strict_cuit_only and len(digits) in (7, 8):
        return digits

    if len(digits) != 11:
        msg = (
            "El CUIT debe tener exactamente 11 dígitos."
            if strict_cuit_only
            else "El CUIT/CUIL debe tener 11 dígitos (o 7-8 dígitos si es DNI)."
        )
        raise BusinessRuleViolationError(msg)

    weighted_sum = sum(int(digits[i]) * _CUIT_WEIGHTS[i] for i in range(10))
    mod = 11 - (weighted_sum % 11)
    expected_verifier = 0 if mod == 11 else (9 if mod == 10 else mod)

    if int(digits[10]) != expected_verifier:
        raise BusinessRuleViolationError(
            "El CUIT/CUIL ingresado es inválido (dígito verificador Módulo 11 incorrecto)."
        )

    return f"{digits[:2]}-{digits[2:10]}-{digits[10]}"


def split_net_and_vat_from_final(
    final_amount: Decimal, vat_rate: Decimal
) -> tuple[Decimal, Decimal]:
    """Extrae Neto Gravado e IVA contenido a partir del importe final (Neto + IVA = Final)."""
    clean_final = quantize_money(Decimal(final_amount))
    clean_rate = quantize_money(Decimal(vat_rate))
    if clean_final <= Decimal("0.00") or clean_rate <= Decimal("0.00"):
        return clean_final, Decimal("0.00")
    divisor = Decimal("1") + (clean_rate / Decimal("100"))
    net = quantize_money(clean_final / divisor)
    vat = quantize_money(clean_final - net)
    return net, vat


def resolve_arca_doc_receptor(tax_id: str | None) -> tuple[int, int]:
    """Devuelve (DocTipo, DocNro) según tabla oficial de documentos de WSFEv1 ARCA."""
    if not tax_id:
        return 99, 0
    digits = "".join(ch for ch in tax_id if ch.isdigit())
    if len(digits) == 11:
        return 80, int(digits)
    if len(digits) in (7, 8):
        return 96, int(digits)
    return 99, 0


def build_arca_qr_url(
    *,
    issue_date: date,
    issuer_cuit: str | None,
    point_of_sale: int,
    invoice_type: ArgentineInvoiceType,
    fiscal_voucher_number: int | None,
    total_amount: Decimal,
    customer_tax_id: str | None,
    cae: str | None,
) -> str | None:
    """Construye la URL oficial del Código QR de ARCA conforme a la RG 4892/2020."""
    cbte_tipo = invoice_type.arca_cbte_tipo
    if not cae or not fiscal_voucher_number or cbte_tipo is None or not issuer_cuit:
        return None
    cuit_digits = "".join(ch for ch in issuer_cuit if ch.isdigit())
    if len(cuit_digits) != 11:
        return None

    doc_tipo, doc_nro = resolve_arca_doc_receptor(customer_tax_id)
    cod_aut: int | str = int(cae) if cae.isdigit() else cae
    payload = {
        "ver": 1,
        "fecha": issue_date.isoformat(),
        "cuit": int(cuit_digits),
        "ptoVta": point_of_sale,
        "tipoCmp": cbte_tipo,
        "nroCmp": fiscal_voucher_number,
        "importe": float(quantize_money(total_amount)),
        "moneda": "PES",
        "ctz": 1,
        "tipoDocRec": doc_tipo,
        "nroDocRec": doc_nro,
        "tipoCodAut": "E",
        "codAut": cod_aut,
    }
    raw_json = json.dumps(payload, separators=(",", ":")).encode()
    encoded = base64.urlsafe_b64encode(raw_json).decode("ascii")
    return f"https://www.arca.gob.ar/fe/qr/?p={encoded}"


@dataclass
class FiscalProfile:
    """Configuración fiscal opcional del negocio emisor + credenciales WSAA/WSFEv1 ARCA."""

    is_fiscal_enabled: bool = False
    business_name: str | None = None
    cuit: str | None = None
    tax_condition: TaxCondition = TaxCondition.MONOTRIBUTO
    point_of_sale: int = 1
    gross_income_number: str | None = None
    fiscal_address: str | None = None
    activity_start_date: date | None = None
    arca_environment: ArcaEnvironment = ArcaEnvironment.DISABLED
    certificate_pem: str | None = None
    private_key_pem: str | None = None
    wsaa_token: str | None = None
    wsaa_sign: str | None = None
    wsaa_expires_at: datetime | None = None
    id: UUID = field(default_factory=uuid4)
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        self._normalize_and_validate()

    def update(
        self,
        is_fiscal_enabled: bool,
        business_name: str | None = None,
        cuit: str | None = None,
        tax_condition: TaxCondition = TaxCondition.MONOTRIBUTO,
        point_of_sale: int = 1,
        gross_income_number: str | None = None,
        fiscal_address: str | None = None,
        activity_start_date: date | None = None,
        arca_environment: ArcaEnvironment | None = None,
        certificate_pem: str | None = None,
        private_key_pem: str | None = None,
        clear_credentials: bool = False,
    ) -> None:
        prev_env = self.arca_environment
        prev_cuit = self.cuit
        self.is_fiscal_enabled = is_fiscal_enabled
        self.business_name = business_name
        self.cuit = cuit
        self.tax_condition = tax_condition
        self.point_of_sale = point_of_sale
        self.gross_income_number = gross_income_number
        self.fiscal_address = fiscal_address
        self.activity_start_date = activity_start_date

        if arca_environment is not None:
            self.arca_environment = arca_environment

        if clear_credentials:
            self.certificate_pem = None
            self.private_key_pem = None
            self.clear_wsaa_ticket()
        else:
            if certificate_pem is not None and certificate_pem.strip():
                self.certificate_pem = certificate_pem.strip()
                self.clear_wsaa_ticket()
            if private_key_pem is not None and private_key_pem.strip():
                self.private_key_pem = private_key_pem.strip()
                self.clear_wsaa_ticket()

        self.updated_at = datetime.now(UTC)
        self._normalize_and_validate()
        if self.arca_environment != prev_env or self.cuit != prev_cuit:
            self.clear_wsaa_ticket()

    def cache_wsaa_ticket(self, token: str, sign: str, expires_at: datetime) -> None:
        self.wsaa_token = token
        self.wsaa_sign = sign
        self.wsaa_expires_at = expires_at
        self.updated_at = datetime.now(UTC)

    def clear_wsaa_ticket(self) -> None:
        self.wsaa_token = None
        self.wsaa_sign = None
        self.wsaa_expires_at = None

    def has_valid_wsaa_ticket(self, now: datetime | None = None) -> bool:
        ref = now or datetime.now(UTC)
        if not self.wsaa_token or not self.wsaa_sign or self.wsaa_expires_at is None:
            return False
        exp = (
            self.wsaa_expires_at.replace(tzinfo=UTC)
            if self.wsaa_expires_at.tzinfo is None
            else self.wsaa_expires_at
        )
        return (exp - ref).total_seconds() > 300

    def _normalize_and_validate(self) -> None:
        self.business_name = (
            self.business_name.strip()
            if self.business_name and self.business_name.strip()
            else None
        )
        self.cuit = normalize_and_validate_tax_id(self.cuit, strict_cuit_only=True)
        self.gross_income_number = (
            self.gross_income_number.strip()
            if self.gross_income_number and self.gross_income_number.strip()
            else None
        )
        self.fiscal_address = (
            self.fiscal_address.strip()
            if self.fiscal_address and self.fiscal_address.strip()
            else None
        )
        if self.point_of_sale < 1 or self.point_of_sale > 99999:
            raise BusinessRuleViolationError(
                "El punto de venta debe estar entre 1 y 99999."
            )
