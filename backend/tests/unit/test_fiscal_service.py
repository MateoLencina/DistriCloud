"""Pruebas unitarias de Módulo Fiscal Argentino, firma CMS WSAA, WSFEv1, CSR y QR (#23, #24)."""

import base64
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization

from app.application.dtos.fiscal_dto import GenerateCsrRequestDto, UpdateFiscalProfileDto
from app.application.dtos.sales_dto import (
    CreateCustomerDto,
    CreateSaleOrderDto,
    CreateSaleOrderLineDto,
)
from app.application.services.fiscal_service import FiscalService
from app.application.services.sales_service import SalesService
from app.domain.entities.catalog import Product
from app.domain.entities.fiscal import FiscalProfile, normalize_and_validate_tax_id
from app.domain.enums import ArcaEnvironment, ArgentineInvoiceType, TaxCondition
from app.domain.exceptions import BusinessRuleViolationError
from app.infrastructure.arca.arca_wsfe_gateway import ArcaWsfeGateway
from tests.unit.test_cash_service import (
    InMemoryCashAccountRepository,
    InMemoryCashMovementRepository,
)
from tests.unit.test_catalog_service import (
    InMemoryProductRepository,
    InMemoryStockMovementRepository,
)
from tests.unit.test_sales_service import (
    InMemoryCustomerRepository,
    InMemorySaleOrderRepository,
)


class InMemoryFiscalProfileRepository:
    def __init__(self) -> None:
        self._profile: FiscalProfile | None = None

    def get_singleton(self) -> FiscalProfile | None:
        return self._profile

    def save(self, profile: FiscalProfile) -> FiscalProfile:
        self._profile = profile
        return profile


def _self_sign_csr(csr_pem: str, key_pem: str) -> str:
    csr = x509.load_pem_x509_csr(csr_pem.encode())
    private_key = serialization.load_pem_private_key(key_pem.encode(), password=None)
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(csr.subject)
        .issuer_name(csr.subject)
        .public_key(csr.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=365))
        .sign(private_key, hashes.SHA256())
    )
    return cert.public_bytes(serialization.Encoding.PEM).decode("ascii")


def test_cuit_cuil_modulo_11_and_dni_validation() -> None:
    assert normalize_and_validate_tax_id(None) is None
    assert normalize_and_validate_tax_id("   ") is None
    assert normalize_and_validate_tax_id("38.123.456") == "38123456"
    assert normalize_and_validate_tax_id("20123456786") == "20-12345678-6"
    assert normalize_and_validate_tax_id("30-71234567-1") == "30-71234567-1"

    with pytest.raises(BusinessRuleViolationError):
        normalize_and_validate_tax_id("20-12345678-9")

    with pytest.raises(BusinessRuleViolationError):
        normalize_and_validate_tax_id("38123456", strict_cuit_only=True)


def test_optional_fiscal_mode_resolves_x_or_factura_a_b_c_with_vat_breakdown() -> None:
    fiscal_repo = InMemoryFiscalProfileRepository()
    gateway = ArcaWsfeGateway()
    fiscal_service = FiscalService(fiscal_repo, arca_gateway=gateway)
    prod_repo = InMemoryProductRepository()
    sales_service = SalesService(
        customer_repo=InMemoryCustomerRepository(),
        order_repo=InMemorySaleOrderRepository(),
        product_repo=prod_repo,
        stock_movement_repo=InMemoryStockMovementRepository(),
        cash_account_repo=InMemoryCashAccountRepository(),
        cash_movement_repo=InMemoryCashMovementRepository(),
        fiscal_repo=fiscal_repo,
        arca_gateway=gateway,
    )
    actor_id = uuid4()

    default_prof = fiscal_service.get_profile()
    assert default_prof.is_fiscal_enabled is False
    assert default_prof.arca_environment == ArcaEnvironment.DISABLED

    prod = prod_repo.save(
        Product(
            code="1",
            name="Yerba Mate 1kg",
            sale_price=Decimal("1210.00"),
            vat_rate=Decimal("21.00"),
        )
    )
    cust_cf = sales_service.create_customer(CreateCustomerDto(name="Kiosco Barrio"))

    order_x = sales_service.create_sale_order(
        CreateSaleOrderDto(
            customer_id=cust_cf.id,
            lines=[
                CreateSaleOrderLineDto(
                    product_id=prod.id, quantity=1, unit_price=Decimal("1210.00")
                )
            ],
        ),
        actor_id=actor_id,
    )
    assert order_x.invoice_type == ArgentineInvoiceType.COMPROBANTE_X

    # Activar modo SIMULACIÓN como Responsable Inscripto y autorizar Factura B con CAE y QR
    fiscal_service.update_profile(
        UpdateFiscalProfileDto(
            is_fiscal_enabled=True,
            business_name="Distribuidora Mayorista SRL",
            cuit="30-71234567-1",
            tax_condition=TaxCondition.RESPONSABLE_INSCRIPTO,
            point_of_sale=2,
            arca_environment=ArcaEnvironment.SIMULATION,
        )
    )
    conn = fiscal_service.test_arca_connection()
    assert conn.ok is True

    order_b = sales_service.create_sale_order(
        CreateSaleOrderDto(
            customer_id=cust_cf.id,
            lines=[
                CreateSaleOrderLineDto(
                    product_id=prod.id, quantity=1, unit_price=Decimal("1210.00")
                )
            ],
        ),
        actor_id=actor_id,
    )
    assert order_b.invoice_type == ArgentineInvoiceType.FACTURA_B

    authorized_b = sales_service.authorize_order_in_arca(order_b.id)
    assert authorized_b.cae is not None
    assert len(authorized_b.cae) == 14
    assert authorized_b.fiscal_voucher_number == 1
    assert authorized_b.arca_qr_url is not None
    assert authorized_b.arca_qr_url.startswith("https://www.arca.gob.ar/fe/qr/?p=")

    # Verificar estructura oficial RG 4892/2020 dentro del QR
    b64_param = authorized_b.arca_qr_url.split("?p=", 1)[1]
    qr_json = json.loads(base64.urlsafe_b64decode(b64_param).decode())
    assert qr_json["ver"] == 1
    assert qr_json["cuit"] == 30712345671
    assert qr_json["ptoVta"] == 2
    assert qr_json["tipoCmp"] == 6
    assert qr_json["nroCmp"] == 1
    assert qr_json["importe"] == 1210.0
    assert qr_json["tipoCodAut"] == "E"


def test_real_pkcs7_wsaa_and_wsfev1_homologation_protocol_with_mock_soap() -> None:
    captured_calls: list[tuple[str, bytes]] = []

    def fake_arca_soap(url: str, soap_action: str, body: bytes) -> bytes:
        captured_calls.append((soap_action, body))
        if "LoginCms" in url:
            return (
                b'<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/">'
                b"<soapenv:Body><loginCmsResponse><loginCmsReturn>"
                b"&lt;loginTicketResponse&gt;&lt;credentials&gt;"
                b"&lt;token&gt;REAL-HOMO-TOKEN&lt;/token&gt;"
                b"&lt;sign&gt;REAL-HOMO-SIGN&lt;/sign&gt;"
                b"&lt;/credentials&gt;&lt;/loginTicketResponse&gt;"
                b"</loginCmsReturn></loginCmsResponse></soapenv:Body></soapenv:Envelope>"
            )
        if "FECompUltimoAutorizado" in soap_action:
            return (
                b'<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
                b"<soap:Body><FECompUltimoAutorizadoResponse>"
                b"<FECompUltimoAutorizadoResult><CbteNro>41</CbteNro>"
                b"</FECompUltimoAutorizadoResult></FECompUltimoAutorizadoResponse>"
                b"</soap:Body></soap:Envelope>"
            )
        return (
            b'<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
            b"<soap:Body><FECAESolicitarResponse><FECAESolicitarResult>"
            b"<FeCabResp><Resultado>A</Resultado></FeCabResp>"
            b"<FeDetResp><FECAEDetResponse>"
            b"<Resultado>A</Resultado>"
            b"<CAE>74998877665544</CAE>"
            b"<CAEFchVto>20270110</CAEFchVto>"
            b"</FECAEDetResponse></FeDetResp>"
            b"</FECAESolicitarResult></FECAESolicitarResponse></soap:Body></soap:Envelope>"
        )

    fiscal_repo = InMemoryFiscalProfileRepository()
    gateway = ArcaWsfeGateway(transport=fake_arca_soap)
    fiscal_service = FiscalService(fiscal_repo, arca_gateway=gateway)
    prod_repo = InMemoryProductRepository()
    sales_service = SalesService(
        customer_repo=InMemoryCustomerRepository(),
        order_repo=InMemorySaleOrderRepository(),
        product_repo=prod_repo,
        stock_movement_repo=InMemoryStockMovementRepository(),
        cash_account_repo=InMemoryCashAccountRepository(),
        cash_movement_repo=InMemoryCashMovementRepository(),
        fiscal_repo=fiscal_repo,
        arca_gateway=gateway,
    )

    # 1. Generar clave RSA + CSR oficial para ARCA desde FiscalService
    csr_res = fiscal_service.generate_csr(
        GenerateCsrRequestDto(cuit="30712345671", business_name="DistriCloud Homo")
    )
    assert "BEGIN CERTIFICATE REQUEST" in csr_res.csr_pem
    saved_prof = fiscal_repo.get_singleton()
    assert saved_prof is not None and saved_prof.private_key_pem is not None

    # 2. Firmar certificado X.509 de prueba correspondiente a esa clave privada
    cert_pem = _self_sign_csr(csr_res.csr_pem, saved_prof.private_key_pem)
    fiscal_service.update_profile(
        UpdateFiscalProfileDto(
            is_fiscal_enabled=True,
            business_name="DistriCloud Homo",
            cuit="30-71234567-1",
            tax_condition=TaxCondition.RESPONSABLE_INSCRIPTO,
            point_of_sale=4,
            arca_environment=ArcaEnvironment.HOMOLOGATION,
            certificate_pem=cert_pem,
        )
    )

    prod = prod_repo.save(
        Product(code="10", name="Aceite 900ml", sale_price=Decimal("2420.00"))
    )
    cust_ri = sales_service.create_customer(
        CreateCustomerDto(
            name="Autoservicio Norte SRL",
            tax_id="20123456786",
            tax_condition=TaxCondition.RESPONSABLE_INSCRIPTO,
        )
    )
    sale = sales_service.create_sale_order(
        CreateSaleOrderDto(
            customer_id=cust_ri.id,
            lines=[
                CreateSaleOrderLineDto(
                    product_id=prod.id, quantity=1, unit_price=Decimal("2420.00")
                )
            ],
        ),
        actor_id=uuid4(),
    )

    auth_sale = sales_service.authorize_order_in_arca(sale.id)
    assert auth_sale.cae == "74998877665544"
    assert auth_sale.fiscal_voucher_number == 42
    assert len(captured_calls) == 3
    # Verificar que FECAESolicitar envió CondicionIVAReceptorId=1 e Id IVA 5 (21%)
    wsfe_xml = captured_calls[2][1].decode()
    assert "<ar:CondicionIVAReceptorId>1</ar:CondicionIVAReceptorId>" in wsfe_xml
    assert "<ar:BaseImp>2000.00</ar:BaseImp>" in wsfe_xml
    assert "<ar:Importe>420.00</ar:Importe>" in wsfe_xml
