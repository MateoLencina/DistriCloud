"""Implementación de WSAA (firma CMS PKCS#7), WSFEv1 (CAE) y generador CSR para ARCA (#24)."""

import base64
import hashlib
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from xml.sax.saxutils import escape

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs7
from cryptography.x509.oid import NameOID

from app.domain.entities.catalog import quantize_money
from app.domain.entities.fiscal import (
    FiscalProfile,
    resolve_arca_doc_receptor,
    split_net_and_vat_from_final,
)
from app.domain.entities.sales import Customer, SaleOrder
from app.domain.enums import ArcaEnvironment, ArgentineInvoiceType, TaxCondition
from app.domain.exceptions import BusinessRuleViolationError

WSAA_URLS: dict[ArcaEnvironment, str] = {
    ArcaEnvironment.HOMOLOGATION: "https://wsaahomo.afip.gov.ar/ws/services/LoginCms",
    ArcaEnvironment.PRODUCTION: "https://wsaa.afip.gov.ar/ws/services/LoginCms",
}

WSFE_URLS: dict[ArcaEnvironment, str] = {
    ArcaEnvironment.HOMOLOGATION: "https://wswhomo.afip.gov.ar/wsfev1/service.asmx",
    ArcaEnvironment.PRODUCTION: "https://servicios1.afip.gov.ar/wsfev1/service.asmx",
}

ARCA_VAT_ID_BY_RATE: dict[Decimal, int] = {
    Decimal("0.00"): 3,
    Decimal("10.50"): 4,
    Decimal("21.00"): 5,
    Decimal("27.00"): 6,
}

SoapTransport = Callable[[str, str, bytes], bytes]


def _default_soap_transport(url: str, soap_action: str, body: bytes) -> bytes:
    headers = {
        "Content-Type": "text/xml; charset=utf-8",
        "SOAPAction": soap_action,
    }
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        err_payload = exc.read()
        if err_payload:
            return err_payload
        raise BusinessRuleViolationError(
            f"Error HTTP {exc.code} al comunicar con los servidores de ARCA."
        ) from exc
    except urllib.error.URLError as exc:
        raise BusinessRuleViolationError(
            f"No se pudo conectar con los servidores de ARCA: {exc.reason}"
        ) from exc


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _find_text(root: ET.Element, target_local_name: str) -> str | None:
    for el in root.iter():
        if _local_tag(el.tag) == target_local_name and el.text and el.text.strip():
            return el.text.strip()
    return None


def _collect_arca_messages(root: ET.Element, container_name: str) -> list[str]:
    messages: list[str] = []
    for container in root.iter():
        if _local_tag(container.tag) == container_name:
            for child in container:
                code = _find_text(child, "Code") or ""
                msg = _find_text(child, "Msg") or ""
                if msg:
                    prefix = f"[{code}] " if code else ""
                    messages.append(f"{prefix}{msg}")
    return messages


class ArcaWsfeGateway:
    """Adaptador criptográfico y SOAP 1.1 para WSAA y WSFEv1 (con modo Simulación local)."""

    def __init__(self, transport: SoapTransport | None = None) -> None:
        self._transport = transport or _default_soap_transport

    def generate_key_and_csr(self, cuit: str, business_name: str) -> tuple[str, str]:
        """Genera clave privada RSA 2048 y archivo CSR con serialNumber='CUIT XXXXXXXXXXX'."""
        cuit_digits = "".join(ch for ch in cuit if ch.isdigit())
        if len(cuit_digits) != 11:
            raise BusinessRuleViolationError(
                "Cargá primero un CUIT válido de 11 dígitos antes de generar el pedido CSR."
            )
        clean_org = (business_name or "Contribuyente DistriCloud").strip()[:64]

        private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        subject = x509.Name(
            [
                x509.NameAttribute(NameOID.COUNTRY_NAME, "AR"),
                x509.NameAttribute(NameOID.ORGANIZATION_NAME, clean_org),
                x509.NameAttribute(NameOID.COMMON_NAME, "DistriCloud ERP"),
                x509.NameAttribute(NameOID.SERIAL_NUMBER, f"CUIT {cuit_digits}"),
            ]
        )
        csr = (
            x509.CertificateSigningRequestBuilder()
            .subject_name(subject)
            .sign(private_key, hashes.SHA256())
        )

        key_pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        ).decode("ascii")
        csr_pem = csr.public_bytes(serialization.Encoding.PEM).decode("ascii")
        return key_pem, csr_pem

    def validate_cert_and_key(self, certificate_pem: str, private_key_pem: str) -> str:
        """Verifica que el certificado .crt y la clave .key sean válidos y correspondan entre sí."""
        cert, key = self._load_x509_and_rsa_key(certificate_pem, private_key_pem)
        cert_pub = cert.public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        key_pub = key.public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        if cert_pub != key_pub:
            raise BusinessRuleViolationError(
                "El certificado (.crt) no coincide con la clave privada (.key) cargada."
            )
        exp_utc = cert.not_valid_after_utc
        if exp_utc <= datetime.now(UTC):
            raise BusinessRuleViolationError(
                f"El certificado digital de ARCA venció el {exp_utc.date().isoformat()}."
            )
        subject_str = cert.subject.rfc4514_string()
        return f"Certificado válido ({subject_str}) — vence {exp_utc.date().isoformat()}"

    def authenticate_wsaa(self, profile: FiscalProfile) -> tuple[str, str, datetime]:
        """Obtiene (token, sign, expires_at) desde caché, Simulación o WSAA real con CMS PKCS#7."""
        if profile.arca_environment == ArcaEnvironment.DISABLED:
            raise BusinessRuleViolationError(
                "La conexión con ARCA está en modo Desactivado. Elegí Simulación, Homologación o Producción."  # noqa: E501
            )
        if not profile.cuit:
            raise BusinessRuleViolationError(
                "Configurá el CUIT del negocio en Datos Fiscales antes de conectar con ARCA."
            )

        if profile.has_valid_wsaa_ticket():
            assert profile.wsaa_token and profile.wsaa_sign and profile.wsaa_expires_at
            return profile.wsaa_token, profile.wsaa_sign, profile.wsaa_expires_at

        if profile.arca_environment == ArcaEnvironment.SIMULATION:
            exp = datetime.now(UTC) + timedelta(hours=12)
            return "SIMULATED-WSAA-TOKEN", "SIMULATED-WSAA-SIGN", exp

        if not profile.certificate_pem or not profile.private_key_pem:
            raise BusinessRuleViolationError(
                "Falta cargar el Certificado (.crt) y/o la Clave Privada (.key) de ARCA."
            )

        self.validate_cert_and_key(profile.certificate_pem, profile.private_key_pem)
        cert, key = self._load_x509_and_rsa_key(
            profile.certificate_pem, profile.private_key_pem
        )

        now = datetime.now(UTC)
        gen_time = (now - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        exp_dt = now + timedelta(hours=12)
        exp_time = exp_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        unique_id = int(now.timestamp())

        tra_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<loginTicketRequest version="1.0">'
            "<header>"
            f"<uniqueId>{unique_id}</uniqueId>"
            f"<generationTime>{gen_time}</generationTime>"
            f"<expirationTime>{exp_time}</expirationTime>"
            "</header>"
            "<service>wsfe</service>"
            "</loginTicketRequest>"
        ).encode()

        cms_der = (
            pkcs7.PKCS7SignatureBuilder()
            .set_data(tra_xml)
            .add_signer(cert, key, hashes.SHA256())
            .sign(serialization.Encoding.DER, [pkcs7.PKCS7Options.Binary])
        )
        cms_b64 = base64.b64encode(cms_der).decode("ascii")

        soap_env = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" '
            'xmlns:wsaa="http://wsaa.view.sua.dvadac.desein.afip.gov">'
            "<soapenv:Header/><soapenv:Body>"
            f"<wsaa:loginCms><wsaa:in0>{escape(cms_b64)}</wsaa:in0></wsaa:loginCms>"
            "</soapenv:Body></soapenv:Envelope>"
        ).encode()

        wsaa_url = WSAA_URLS[profile.arca_environment]
        raw_resp = self._transport(wsaa_url, '""', soap_env)
        resp_root = self._parse_xml(raw_resp, "WSAA")

        fault = _find_text(resp_root, "faultstring")
        if fault:
            raise BusinessRuleViolationError(f"WSAA ARCA rechazó la autenticación: {fault}")

        ticket_xml = _find_text(resp_root, "loginCmsReturn")
        if not ticket_xml:
            raise BusinessRuleViolationError("Respuesta inesperada del servicio WSAA de ARCA.")

        ta_root = self._parse_xml(ticket_xml.encode(), "Ticket WSAA")
        token = _find_text(ta_root, "token")
        sign = _find_text(ta_root, "sign")
        if not token or not sign:
            raise BusinessRuleViolationError("WSAA no devolvió credenciales token/sign válidas.")
        return token, sign, exp_dt

    def authorize_sale_voucher(
        self,
        profile: FiscalProfile,
        order: SaleOrder,
        customer: Customer,
        next_local_number: int,
    ) -> tuple[str, date, int]:
        """Autoriza el comprobante y devuelve (cae_14_digitos, vencimiento_cae, nro_fiscal)."""
        cbte_tipo = order.invoice_type.arca_cbte_tipo
        if cbte_tipo is None:
            raise BusinessRuleViolationError(
                "Solo las Facturas A, B o C pueden solicitar CAE ante ARCA."
            )

        doc_tipo, doc_nro = resolve_arca_doc_receptor(customer.tax_id)
        if order.invoice_type == ArgentineInvoiceType.FACTURA_A and doc_tipo != 80:
            raise BusinessRuleViolationError(
                "Para autorizar una Factura A ante ARCA, el cliente debe tener un CUIT válido de 11 dígitos."  # noqa: E501
            )

        token, sign, _ = self.authenticate_wsaa(profile)

        if profile.arca_environment == ArcaEnvironment.SIMULATION:
            seed = f"{profile.cuit}-{order.id}-{next_local_number}".encode()
            digest_digits = str(int(hashlib.sha256(seed).hexdigest(), 16))[:9].zfill(9)
            sim_cae = f"74526{digest_digits}"
            sim_due = order.created_at.date() + timedelta(days=10)
            return sim_cae, sim_due, max(1, next_local_number)

        assert profile.cuit is not None
        cuit_num = "".join(ch for ch in profile.cuit if ch.isdigit())
        wsfe_url = WSFE_URLS[profile.arca_environment]

        last_nro = self._fetch_last_authorized_voucher(
            wsfe_url=wsfe_url,
            token=token,
            sign=sign,
            cuit_num=cuit_num,
            point_of_sale=profile.point_of_sale,
            cbte_tipo=cbte_tipo,
        )
        next_nro = last_nro + 1

        receptor_cond = customer.tax_condition or TaxCondition.CONSUMIDOR_FINAL
        cbte_fch = order.created_at.strftime("%Y%m%d")
        imp_total, imp_neto, imp_iva, iva_items_xml = self._build_wsfe_amounts_and_iva_xml(order)

        solicitar_soap = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" '
            'xmlns:ar="http://ar.gov.afip.dif.FEV1/">'
            "<soap:Header/><soap:Body><ar:FECAESolicitar>"
            "<ar:Auth>"
            f"<ar:Token>{escape(token)}</ar:Token>"
            f"<ar:Sign>{escape(sign)}</ar:Sign>"
            f"<ar:Cuit>{cuit_num}</ar:Cuit>"
            "</ar:Auth>"
            "<ar:FeCAEReq>"
            "<ar:FeCabReq>"
            "<ar:CantReg>1</ar:CantReg>"
            f"<ar:PtoVta>{profile.point_of_sale}</ar:PtoVta>"
            f"<ar:CbteTipo>{cbte_tipo}</ar:CbteTipo>"
            "</ar:FeCabReq>"
            "<ar:FeDetReq><ar:FECAEDetRequest>"
            "<ar:Concepto>1</ar:Concepto>"
            f"<ar:DocTipo>{doc_tipo}</ar:DocTipo>"
            f"<ar:DocNro>{doc_nro}</ar:DocNro>"
            f"<ar:CbteDesde>{next_nro}</ar:CbteDesde>"
            f"<ar:CbteHasta>{next_nro}</ar:CbteHasta>"
            f"<ar:CbteFch>{cbte_fch}</ar:CbteFch>"
            f"<ar:ImpTotal>{imp_total:.2f}</ar:ImpTotal>"
            "<ar:ImpTotConc>0.00</ar:ImpTotConc>"
            f"<ar:ImpNeto>{imp_neto:.2f}</ar:ImpNeto>"
            "<ar:ImpOpEx>0.00</ar:ImpOpEx>"
            "<ar:ImpTrib>0.00</ar:ImpTrib>"
            f"<ar:ImpIVA>{imp_iva:.2f}</ar:ImpIVA>"
            "<ar:MonId>PES</ar:MonId>"
            "<ar:MonCotiz>1</ar:MonCotiz>"
            f"<ar:CondicionIVAReceptorId>{receptor_cond.arca_receptor_id}</ar:CondicionIVAReceptorId>"
            f"{iva_items_xml}"
            "</ar:FECAEDetRequest></ar:FeDetReq>"
            "</ar:FeCAEReq>"
            "</ar:FECAESolicitar></soap:Body></soap:Envelope>"
        ).encode()

        raw_resp = self._transport(
            wsfe_url,
            '"http://ar.gov.afip.dif.FEV1/FECAESolicitar"',
            solicitar_soap,
        )
        root = self._parse_xml(raw_resp, "WSFEv1 FECAESolicitar")

        fault = _find_text(root, "faultstring")
        if fault:
            raise BusinessRuleViolationError(f"Error SOAP en WSFEv1 ARCA: {fault}")

        errors = _collect_arca_messages(root, "Errors")
        obs = _collect_arca_messages(root, "Observaciones")
        resultado = _find_text(root, "Resultado")
        cae = _find_text(root, "CAE")
        cae_vto_raw = _find_text(root, "CAEFchVto")

        if resultado != "A" or not cae or not cae_vto_raw:
            details = "; ".join([*errors, *obs]) or "Comprobante rechazado por ARCA."
            raise BusinessRuleViolationError(f"ARCA rechazó el comprobante: {details}")

        due_date = datetime.strptime(cae_vto_raw, "%Y%m%d").date()
        return cae, due_date, next_nro

    def _fetch_last_authorized_voucher(
        self,
        *,
        wsfe_url: str,
        token: str,
        sign: str,
        cuit_num: str,
        point_of_sale: int,
        cbte_tipo: int,
    ) -> int:
        soap_body = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/" '
            'xmlns:ar="http://ar.gov.afip.dif.FEV1/">'
            "<soap:Header/><soap:Body><ar:FECompUltimoAutorizado>"
            "<ar:Auth>"
            f"<ar:Token>{escape(token)}</ar:Token>"
            f"<ar:Sign>{escape(sign)}</ar:Sign>"
            f"<ar:Cuit>{cuit_num}</ar:Cuit>"
            "</ar:Auth>"
            f"<ar:PtoVta>{point_of_sale}</ar:PtoVta>"
            f"<ar:CbteTipo>{cbte_tipo}</ar:CbteTipo>"
            "</ar:FECompUltimoAutorizado></soap:Body></soap:Envelope>"
        ).encode()

        raw_resp = self._transport(
            wsfe_url,
            '"http://ar.gov.afip.dif.FEV1/FECompUltimoAutorizado"',
            soap_body,
        )
        root = self._parse_xml(raw_resp, "WSFEv1 FECompUltimoAutorizado")
        errors = _collect_arca_messages(root, "Errors")
        if errors:
            raise BusinessRuleViolationError(
                f"Error al consultar numeración en ARCA: {'; '.join(errors)}"
            )
        cbte_nro_txt = _find_text(root, "CbteNro")
        return int(cbte_nro_txt) if cbte_nro_txt and cbte_nro_txt.isdigit() else 0

    @staticmethod
    def _build_wsfe_amounts_and_iva_xml(
        order: SaleOrder,
    ) -> tuple[Decimal, Decimal, Decimal, str]:
        total = order.total_amount
        if order.invoice_type == ArgentineInvoiceType.FACTURA_C:
            return total, total, Decimal("0.00"), ""

        ratio = (
            (total / order.subtotal_amount)
            if order.subtotal_amount > Decimal("0.00")
            else Decimal("1")
        )
        grouped_finals: dict[Decimal, Decimal] = {}
        for line in order.lines:
            prorated = quantize_money(line.line_total * ratio)
            grouped_finals[line.vat_rate] = quantize_money(
                grouped_finals.get(line.vat_rate, Decimal("0.00")) + prorated
            )

        diff = quantize_money(total - sum(grouped_finals.values(), Decimal("0.00")))
        if diff != Decimal("0.00") and grouped_finals:
            top_rate = max(grouped_finals, key=lambda r: grouped_finals[r])
            grouped_finals[top_rate] = quantize_money(grouped_finals[top_rate] + diff)

        imp_neto = Decimal("0.00")
        imp_iva = Decimal("0.00")
        alic_nodes: list[str] = []

        for rate, rate_final in sorted(grouped_finals.items()):
            base_imp, iva_amt = split_net_and_vat_from_final(rate_final, rate)
            imp_neto = quantize_money(imp_neto + base_imp)
            imp_iva = quantize_money(imp_iva + iva_amt)
            arca_iva_id = ARCA_VAT_ID_BY_RATE.get(rate, 5)
            alic_nodes.append(
                "<ar:AlicIva>"
                f"<ar:Id>{arca_iva_id}</ar:Id>"
                f"<ar:BaseImp>{base_imp:.2f}</ar:BaseImp>"
                f"<ar:Importe>{iva_amt:.2f}</ar:Importe>"
                "</ar:AlicIva>"
            )

        iva_xml = f"<ar:Iva>{''.join(alic_nodes)}</ar:Iva>" if alic_nodes else ""
        return total, imp_neto, imp_iva, iva_xml

    @staticmethod
    def _load_x509_and_rsa_key(
        cert_pem: str, key_pem: str
    ) -> tuple[x509.Certificate, rsa.RSAPrivateKey]:
        try:
            cert = x509.load_pem_x509_certificate(cert_pem.strip().encode())
        except ValueError as exc:
            raise BusinessRuleViolationError(
                "El archivo de Certificado (.crt) no tiene un formato PEM X.509 válido."
            ) from exc

        try:
            loaded_key = serialization.load_pem_private_key(
                key_pem.strip().encode(), password=None
            )
        except ValueError as exc:
            raise BusinessRuleViolationError(
                "La Clave Privada (.key) no tiene un formato PEM válido o tiene contraseña."
            ) from exc

        if not isinstance(loaded_key, rsa.RSAPrivateKey):
            raise BusinessRuleViolationError(
                "ARCA requiere una clave privada de tipo RSA."
            )
        return cert, loaded_key

    @staticmethod
    def _parse_xml(raw_bytes: bytes, service_label: str) -> ET.Element:
        try:
            return ET.fromstring(raw_bytes)
        except ET.ParseError as exc:
            raise BusinessRuleViolationError(
                f"Respuesta XML inválida desde {service_label} de ARCA."
            ) from exc
