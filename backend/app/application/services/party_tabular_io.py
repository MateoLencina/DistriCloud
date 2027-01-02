"""Lectura tabular (.xlsx y .csv) de Clientes y Proveedores compatible con Odoo y Excel (#46)."""

from dataclasses import dataclass
from typing import Literal

from app.application.services.product_tabular_io import (
    _clean_odoo_text,
    _normalize_header,
    read_csv_grid,
    read_xlsx_grid,
)
from app.domain.entities.fiscal import normalize_and_validate_tax_id
from app.domain.enums import TaxCondition
from app.domain.exceptions import BusinessRuleViolationError

_PARTY_NAME_ALIASES = {
    "nombre",
    "name",
    "cliente",
    "proveedor",
    "razon social",
    "display name",
    "nombre mostrado",
    "empresa",
    "comercio",
    "negocio",
    "contacto",
}
_TAX_ID_ALIASES = {
    "cuit",
    "cuil",
    "dni",
    "cuit/cuil/dni",
    "cuit / cuil / dni",
    "cuit/cuil",
    "cuit/dni",
    "vat",
    "nif",
    "tax id",
    "identificacion fiscal",
    "numero de identificacion",
    "documento",
}
_TAX_COND_ALIASES = {
    "condicion iva",
    "condicion frente al iva",
    "responsabilidad afip",
    "tipo de responsabilidad afip",
    "afip responsibility type",
    "l10n ar afip responsibility type id",
    "tax condition",
    "iva",
}
_CITY_ALIASES = {
    "ciudad",
    "city",
    "localidad",
    "municipio",
    "pueblo",
}
_ADDRESS_ALIASES = {
    "direccion",
    "address",
    "calle",
    "street",
    "domicilio",
    "calle y numero",
}
_PHONE_ALIASES = {
    "telefono",
    "phone",
    "celular",
    "mobile",
    "movil",
    "whatsapp",
    "tel",
}
_EMAIL_ALIASES = {
    "email",
    "correo",
    "correo electronico",
    "mail",
    "e-mail",
}
_PARTY_TYPE_ALIASES = {
    "tipo",
    "tipo de contacto",
    "rol",
    "type",
    "party type",
    "perfil",
}


@dataclass
class ParsedPartyRow:
    row_number: int
    name: str
    party_type: Literal["CUSTOMER", "SUPPLIER"] | None = None
    tax_id: str | None = None
    tax_condition: TaxCondition | None = None
    city: str | None = None
    address: str | None = None
    phone: str | None = None
    email: str | None = None


def parse_flexible_party_type(
    raw: str | None,
) -> Literal["CUSTOMER", "SUPPLIER"] | None:
    cleaned = _clean_odoo_text(raw)
    if cleaned is None:
        return None
    norm = _normalize_header(cleaned)
    if any(w in norm for w in ("proveed", "supplier", "vendor", "acreedor")):
        return "SUPPLIER"
    if any(w in norm for w in ("client", "customer", "kiosco", "comercio", "comprador")):
        return "CUSTOMER"
    return None


def parse_flexible_tax_condition(raw: str | None) -> TaxCondition | None:
    """Mapea textos de Odoo o Excel ('Responsable Inscripto', 'Monotributo') a TaxCondition."""
    cleaned = _clean_odoo_text(raw)
    if cleaned is None:
        return None
    norm = _normalize_header(cleaned)
    if "inscripto" in norm:
        return TaxCondition.RESPONSABLE_INSCRIPTO
    if "monotrib" in norm:
        return TaxCondition.MONOTRIBUTO
    if "exento" in norm:
        return TaxCondition.EXENTO
    if "consumidor" in norm or norm == "cf":
        return TaxCondition.CONSUMIDOR_FINAL
    return None


def _clean_argentine_tax_id(raw: str | None) -> str | None:
    cleaned = _clean_odoo_text(raw)
    if cleaned is None:
        return None
    # Odoo l10n_ar suele exportar CUIT con prefijo de país 'AR20123456786'
    upper = cleaned.strip().upper()
    if upper.startswith("AR") and any(ch.isdigit() for ch in upper[2:]):
        cleaned = upper[2:].strip()
    return cleaned


def parse_party_table(
    filename: str, raw_bytes: bytes, entity_label: str = "registros"
) -> tuple[list[ParsedPartyRow], list[str]]:
    """Convierte un archivo .xlsx o .csv en filas validadas de Clientes o Proveedores."""
    if not raw_bytes:
        raise BusinessRuleViolationError("El archivo seleccionado está vacío.")

    lower_name = filename.strip().lower()
    if lower_name.endswith(".xlsx"):
        grid = read_xlsx_grid(raw_bytes)
    elif lower_name.endswith(".csv") or lower_name.endswith(".txt"):
        grid = read_csv_grid(raw_bytes)
    else:
        raise BusinessRuleViolationError(
            "Formato no soportado. Subí un archivo Excel (.xlsx) o CSV (.csv)."
        )

    non_empty_rows = [r for r in grid if any(cell.strip() for cell in r)]
    if len(non_empty_rows) < 2:
        raise BusinessRuleViolationError(
            f"El archivo debe contener encabezados y al menos una fila de {entity_label}."
        )

    col_map: dict[str, int] = {}
    for idx, raw_h in enumerate(non_empty_rows[0]):
        norm = _normalize_header(raw_h)
        if not norm:
            continue
        if norm in _PARTY_NAME_ALIASES and "name" not in col_map:
            col_map["name"] = idx
        elif norm in _TAX_ID_ALIASES and "tax_id" not in col_map:
            col_map["tax_id"] = idx
        elif norm in _TAX_COND_ALIASES and "tax_condition" not in col_map:
            col_map["tax_condition"] = idx
        elif norm in _CITY_ALIASES and "city" not in col_map:
            col_map["city"] = idx
        elif norm in _ADDRESS_ALIASES and "address" not in col_map:
            col_map["address"] = idx
        elif norm in _PHONE_ALIASES and "phone" not in col_map:
            col_map["phone"] = idx
        elif norm in _EMAIL_ALIASES and "email" not in col_map:
            col_map["email"] = idx
        elif norm in _PARTY_TYPE_ALIASES and "party_type" not in col_map:
            col_map["party_type"] = idx

    if "name" not in col_map:
        raise BusinessRuleViolationError(
            "No se encontró la columna 'Nombre' (o 'Cliente' / 'Proveedor' / 'Name')."
        )

    def get_cell(row: list[str], key: str) -> str | None:
        pos = col_map.get(key)
        if pos is None or pos >= len(row):
            return None
        return row[pos]

    parsed: list[ParsedPartyRow] = []
    warnings: list[str] = []

    for offset, row in enumerate(non_empty_rows[1:], start=2):
        name = _clean_odoo_text(get_cell(row, "name"))
        if name is None or len(name) < 2:
            warnings.append(f"Fila {offset}: omitida por no tener un nombre válido.")
            continue

        clean_name = name[:120]
        raw_tax = _clean_argentine_tax_id(get_cell(row, "tax_id"))
        valid_tax: str | None = None
        if raw_tax:
            try:
                valid_tax = normalize_and_validate_tax_id(raw_tax)
            except BusinessRuleViolationError:
                warnings.append(
                    f"Fila {offset} ('{clean_name}'): CUIT/DNI '{raw_tax}' inválido omitido."
                )

        raw_email = _clean_odoo_text(get_cell(row, "email"))
        valid_email: str | None = None
        if raw_email:
            low_mail = raw_email.lower()[:255]
            if "@" in low_mail and "." in low_mail.split("@")[-1]:
                valid_email = low_mail
            else:
                warnings.append(
                    f"Fila {offset} ('{clean_name}'): email '{raw_email}' inválido omitido."
                )

        city = _clean_odoo_text(get_cell(row, "city"))
        address = _clean_odoo_text(get_cell(row, "address"))
        phone = _clean_odoo_text(get_cell(row, "phone"))

        parsed.append(
            ParsedPartyRow(
                row_number=offset,
                name=clean_name,
                party_type=parse_flexible_party_type(get_cell(row, "party_type")),
                tax_id=valid_tax,
                tax_condition=parse_flexible_tax_condition(get_cell(row, "tax_condition")),
                city=city[:100] if city else None,
                address=address[:200] if address else None,
                phone=phone[:60] if phone else None,
                email=valid_email,
            )
        )

    if not parsed:
        raise BusinessRuleViolationError(
            f"No se encontraron filas válidas de {entity_label} para importar."
        )

    return parsed, warnings
