"""Lectura y escritura tabular (.xlsx OpenXML y .csv) compatible con Odoo y Excel (#19)."""

import csv
import io
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from xml.sax.saxutils import escape

from app.domain.exceptions import BusinessRuleViolationError

_MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_NS = {"s": _MAIN_NS}

_CODE_ALIASES = {
    "codigo",
    "code",
    "id",
    "referencia interna",
    "internal reference",
    "default_code",
    "sku",
    "ref",
}
_NAME_ALIASES = {
    "nombre",
    "name",
    "producto",
    "product",
    "descripcion",
    "description",
    "nombre del producto",
    "product name",
}
_CATEGORY_ALIASES = {
    "categoria",
    "category",
    "categoria de producto",
    "categoria del producto",
    "product category",
    "categ_id",
    "rubro",
}
_COST1_ALIASES = {
    "costo",
    "coste",
    "cost",
    "costo 1",
    "precio de costo",
    "precio costo",
    "precio costo 1",
    "cost_price_1",
    "cost price",
    "standard_price",
}
_COST2_ALIASES = {
    "costo 2",
    "coste 2",
    "precio de costo 2",
    "precio costo 2",
    "cost_price_2",
}
_MARGIN_ALIASES = {
    "margen",
    "margen %",
    "porcentaje margen",
    "margin",
    "margin_percent",
    "ganancia %",
}
_SALE_ALIASES = {
    "precio de venta",
    "precio venta",
    "venta",
    "precio",
    "sale_price",
    "sales price",
    "list_price",
    "precio publico",
    "public price",
}
_STOCK_ALIASES = {
    "stock",
    "cantidad",
    "cantidad real",
    "cantidad disponible",
    "cantidad a mano",
    "a mano",
    "unidades",
    "existencias",
    "current_stock",
    "initial_stock",
    "qty_available",
    "quantity on hand",
    "on hand",
}
_VAT_ALIASES = {
    "iva",
    "iva %",
    "alicuota iva",
    "impuestos",
    "impuesto",
    "impuestos del cliente",
    "customer taxes",
    "vat_rate",
    "taxes",
}


@dataclass
class ParsedImportRow:
    row_number: int
    name: str
    code: str | None = None
    category_name: str | None = None
    cost_price_1: Decimal = Decimal("0.00")
    cost_price_2: Decimal | None = None
    margin_percent: Decimal = Decimal("0.00")
    sale_price: Decimal | None = None
    vat_rate: Decimal = Decimal("21.00")
    stock: int | None = None


def _normalize_header(raw: str) -> str:
    stripped = raw.strip().lower()
    decomposed = unicodedata.normalize("NFKD", stripped)
    no_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(no_accents.replace("_", " ").split())


def _clean_odoo_text(raw: str | None) -> str | None:
    if raw is None:
        return None
    val = raw.strip()
    if not val or val.lower() == "false":
        return None
    return val


def parse_flexible_decimal(raw: str | None) -> Decimal | None:
    """Convierte importes con formato argentino ($ 1.250,50) o inglés (1,250.50) a Decimal."""
    cleaned = _clean_odoo_text(raw)
    if cleaned is None:
        return None
    txt = cleaned.replace("$", "").replace("%", "").replace(" ", "").strip()
    if not txt or txt == "-":
        return None
    if "," in txt and "." in txt:
        if txt.rfind(",") > txt.rfind("."):
            txt = txt.replace(".", "").replace(",", ".")
        else:
            txt = txt.replace(",", "")
    elif "," in txt:
        txt = txt.replace(",", ".")
    try:
        return Decimal(txt)
    except InvalidOperation:
        return None


def parse_flexible_vat_rate(raw: str | None) -> Decimal:
    """Extrae alícuota IVA argentina (0, 10.5, 21, 27) desde textos como 'IVA 21%' o '10,5'."""
    cleaned = _clean_odoo_text(raw)
    if cleaned is None:
        return Decimal("21.00")
    lower = cleaned.lower()
    if "exento" in lower or "no gravado" in lower:
        return Decimal("0.00")
    digits_only = "".join(
        ch for ch in cleaned if ch.isdigit() or ch in (",", ".")
    )
    val = parse_flexible_decimal(digits_only)
    if val in (Decimal("0"), Decimal("10.5"), Decimal("21"), Decimal("27")):
        return val.quantize(Decimal("0.01"))
    return Decimal("21.00")


def parse_flexible_stock(raw: str | None) -> int | None:
    dec = parse_flexible_decimal(raw)
    if dec is None:
        return None
    return int(dec.to_integral_value())


def extract_leaf_category(raw: str | None) -> str | None:
    """Convierte rutas de Odoo ('All / Saleable / Golosinas') en el nombre limpio ('Golosinas')."""
    cleaned = _clean_odoo_text(raw)
    if cleaned is None:
        return None
    if "/" in cleaned:
        parts = [p.strip() for p in cleaned.split("/") if p.strip()]
        if parts:
            cleaned = parts[-1]
    return cleaned[:80] if len(cleaned) >= 2 else None


def _col_letters_to_index(cell_ref: str) -> int:
    letters = "".join(ch for ch in cell_ref if ch.isalpha()).upper()
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return max(0, idx - 1)


def _index_to_col_letters(index: int) -> str:
    n = index + 1
    chars: list[str] = []
    while n > 0:
        n, rem = divmod(n - 1, 26)
        chars.append(chr(ord("A") + rem))
    return "".join(reversed(chars))


def read_xlsx_grid(raw_bytes: bytes) -> list[list[str]]:
    """Lee la primera hoja de un archivo .xlsx OpenXML usando solo librería estándar."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw_bytes))
    except zipfile.BadZipFile as exc:
        raise BusinessRuleViolationError(
            "El archivo .xlsx no es un documento Excel válido."
        ) from exc

    with archive:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in archive.namelist():
            ss_root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            for si in ss_root.findall("s:si", _NS):
                texts = [t.text or "" for t in si.findall(".//s:t", _NS)]
                shared_strings.append("".join(texts))

        sheet_names = sorted(
            name
            for name in archive.namelist()
            if name.startswith("xl/worksheets/sheet") and name.endswith(".xml")
        )
        if not sheet_names:
            raise BusinessRuleViolationError("El archivo Excel no contiene hojas de cálculo.")

        sheet_root = ET.fromstring(archive.read(sheet_names[0]))
        grid: list[list[str]] = []

        for row_el in sheet_root.findall(".//s:sheetData/s:row", _NS):
            cells_map: dict[int, str] = {}
            max_col = -1
            for seq_idx, cell_el in enumerate(row_el.findall("s:c", _NS)):
                ref = cell_el.attrib.get("r", "")
                col_idx = _col_letters_to_index(ref) if ref else seq_idx
                max_col = max(max_col, col_idx)
                cell_type = cell_el.attrib.get("t", "")

                value = ""
                if cell_type == "inlineStr":
                    texts = [t.text or "" for t in cell_el.findall(".//s:t", _NS)]
                    value = "".join(texts)
                else:
                    v_el = cell_el.find("s:v", _NS)
                    raw_val = v_el.text if v_el is not None and v_el.text is not None else ""
                    if cell_type == "s" and raw_val.isdigit():
                        s_idx = int(raw_val)
                        value = shared_strings[s_idx] if s_idx < len(shared_strings) else ""
                    else:
                        value = raw_val
                cells_map[col_idx] = value

            if max_col >= 0:
                grid.append([cells_map.get(i, "") for i in range(max_col + 1)])
        return grid


def read_csv_grid(raw_bytes: bytes) -> list[list[str]]:
    """Lee un archivo CSV detectando codificación (UTF-8 / Latin-1) y separador (, o ;)."""
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1")

    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return []

    first_line = lines[0]
    delimiter = ";" if first_line.count(";") > first_line.count(",") else ","
    if "\t" in first_line and first_line.count("\t") > max(
        first_line.count(";"), first_line.count(",")
    ):
        delimiter = "\t"

    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    return [list(row) for row in reader]


def parse_product_table(
    filename: str, raw_bytes: bytes
) -> tuple[list[ParsedImportRow], list[str]]:
    """Convierte un archivo .xlsx o .csv (de Odoo o propio) en filas tipadas de productos."""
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
            "El archivo debe contener una fila de encabezados y al menos un producto."
        )

    raw_headers = non_empty_rows[0]
    col_map: dict[str, int] = {}
    for idx, raw_h in enumerate(raw_headers):
        norm = _normalize_header(raw_h)
        if not norm:
            continue
        if norm in _CODE_ALIASES and "code" not in col_map:
            col_map["code"] = idx
        elif norm in _NAME_ALIASES and "name" not in col_map:
            col_map["name"] = idx
        elif norm in _CATEGORY_ALIASES and "category" not in col_map:
            col_map["category"] = idx
        elif norm in _COST1_ALIASES and "cost1" not in col_map:
            col_map["cost1"] = idx
        elif norm in _COST2_ALIASES and "cost2" not in col_map:
            col_map["cost2"] = idx
        elif norm in _MARGIN_ALIASES and "margin" not in col_map:
            col_map["margin"] = idx
        elif norm in _SALE_ALIASES and "sale" not in col_map:
            col_map["sale"] = idx
        elif norm in _STOCK_ALIASES and "stock" not in col_map:
            col_map["stock"] = idx
        elif norm in _VAT_ALIASES and "vat" not in col_map:
            col_map["vat"] = idx

    if "name" not in col_map:
        raise BusinessRuleViolationError(
            "No se encontró la columna 'Nombre' (o 'Name' / 'Producto') en el archivo."
        )

    def get_cell(row: list[str], key: str) -> str | None:
        pos = col_map.get(key)
        if pos is None or pos >= len(row):
            return None
        return row[pos]

    parsed: list[ParsedImportRow] = []
    warnings: list[str] = []

    for offset, row in enumerate(non_empty_rows[1:], start=2):
        name = _clean_odoo_text(get_cell(row, "name"))
        if name is None or len(name) < 2:
            warnings.append(f"Fila {offset}: omitida por no tener un nombre válido.")
            continue

        code = _clean_odoo_text(get_cell(row, "code"))
        cost1 = parse_flexible_decimal(get_cell(row, "cost1")) or Decimal("0.00")
        cost2 = parse_flexible_decimal(get_cell(row, "cost2"))
        margin = parse_flexible_decimal(get_cell(row, "margin")) or Decimal("0.00")
        sale = parse_flexible_decimal(get_cell(row, "sale"))
        vat_rate = parse_flexible_vat_rate(get_cell(row, "vat"))
        stock = parse_flexible_stock(get_cell(row, "stock"))

        if cost1 < Decimal("0"):
            cost1 = Decimal("0.00")
        if cost2 is not None and cost2 < Decimal("0"):
            cost2 = None
        if margin < Decimal("0"):
            margin = Decimal("0.00")
        if sale is not None and sale < Decimal("0"):
            sale = Decimal("0.00")

        parsed.append(
            ParsedImportRow(
                row_number=offset,
                name=name[:140],
                code=code[:40].upper() if code else None,
                category_name=extract_leaf_category(get_cell(row, "category")),
                cost_price_1=cost1,
                cost_price_2=cost2,
                margin_percent=margin,
                sale_price=sale,
                vat_rate=vat_rate,
                stock=stock,
            )
        )

    if not parsed:
        raise BusinessRuleViolationError(
            "No se encontraron filas válidas de productos para importar."
        )

    return parsed, warnings


def write_csv_bytes(headers: list[str], rows: list[list[str | int | Decimal]]) -> bytes:
    """Genera CSV con BOM UTF-8 (compatible con Excel en español y Odoo)."""
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=",", lineterminator="\r\n")
    writer.writerow(headers)
    for row in rows:
        writer.writerow([str(v) if v is not None else "" for v in row])
    return buf.getvalue().encode("utf-8-sig")


def write_xlsx_bytes(
    headers: list[str],
    rows: list[list[str | int | Decimal]],
    sheet_name: str = "Productos",
) -> bytes:
    """Genera un archivo Excel OpenXML (.xlsx) estándar sin dependencias externas."""
    safe_sheet = escape(sheet_name.strip()[:31] or "Datos")
    all_rows: list[list[str | int | Decimal]] = [headers, *rows]
    xml_rows: list[str] = []

    for r_idx, row in enumerate(all_rows, start=1):
        cells_xml: list[str] = []
        for c_idx, val in enumerate(row):
            ref = f"{_index_to_col_letters(c_idx)}{r_idx}"
            if r_idx > 1 and isinstance(val, int | Decimal):
                cells_xml.append(f'<c r="{ref}"><v>{val}</v></c>')
            else:
                safe_txt = escape(str(val) if val is not None else "")
                cells_xml.append(
                    f'<c r="{ref}" t="inlineStr"><is><t>{safe_txt}</t></is></c>'
                )
        xml_rows.append(f'<row r="{r_idx}">{"".join(cells_xml)}</row>')

    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<worksheet xmlns="{_MAIN_NS}">'
        f"<sheetData>{''.join(xml_rows)}</sheetData>"
        "</worksheet>"
    )
    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" '
        'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        "</Types>"
    )
    root_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<workbook xmlns="{_MAIN_NS}" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets><sheet name="{safe_sheet}" sheetId="1" r:id="rId1"/></sheets>'
        "</workbook>"
    )
    wb_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet1.xml"/>'
        "</Relationships>"
    )

    out = io.BytesIO()
    with zipfile.ZipFile(out, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", root_rels_xml)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return out.getvalue()
