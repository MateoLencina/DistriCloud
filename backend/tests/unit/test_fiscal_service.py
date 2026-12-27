"""Pruebas unitarias del Módulo Fiscal Argentino Opcional (CUIT Módulo 11, IVA y A/B/C/X)."""

from decimal import Decimal
from uuid import uuid4

import pytest

from app.application.dtos.fiscal_dto import UpdateFiscalProfileDto
from app.application.dtos.sales_dto import (
    CreateCustomerDto,
    CreateSaleOrderDto,
    CreateSaleOrderLineDto,
)
from app.application.services.fiscal_service import FiscalService
from app.application.services.sales_service import SalesService
from app.domain.entities.catalog import Product
from app.domain.entities.fiscal import FiscalProfile, normalize_and_validate_tax_id
from app.domain.enums import ArgentineInvoiceType, TaxCondition
from app.domain.exceptions import BusinessRuleViolationError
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


def test_cuit_cuil_modulo_11_and_dni_validation() -> None:
    assert normalize_and_validate_tax_id(None) is None
    assert normalize_and_validate_tax_id("   ") is None
    assert normalize_and_validate_tax_id("38.123.456") == "38123456"
    assert normalize_and_validate_tax_id("20123456786") == "20-12345678-6"
    assert normalize_and_validate_tax_id("30-71234567-1") == "30-71234567-1"

    # Digito verificador invalido
    with pytest.raises(BusinessRuleViolationError):
        normalize_and_validate_tax_id("20-12345678-9")

    # En CUIT de empresa emisora no se acepta DNI de 8 digitos
    with pytest.raises(BusinessRuleViolationError):
        normalize_and_validate_tax_id("38123456", strict_cuit_only=True)


def test_optional_fiscal_mode_resolves_x_or_factura_a_b_c_with_vat_breakdown() -> None:
    fiscal_repo = InMemoryFiscalProfileRepository()
    fiscal_service = FiscalService(fiscal_repo)
    prod_repo = InMemoryProductRepository()
    sales_service = SalesService(
        customer_repo=InMemoryCustomerRepository(),
        order_repo=InMemorySaleOrderRepository(),
        product_repo=prod_repo,
        stock_movement_repo=InMemoryStockMovementRepository(),
        cash_account_repo=InMemoryCashAccountRepository(),
        cash_movement_repo=InMemoryCashMovementRepository(),
        fiscal_repo=fiscal_repo,
    )
    actor_id = uuid4()

    # 1. Por defecto el módulo fiscal está DESACTIVADO: todo funciona sin CUIT ni IVA -> Tipo X
    default_prof = fiscal_service.get_profile()
    assert default_prof.is_fiscal_enabled is False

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
    assert order_x.net_amount == Decimal("1210.00")
    assert order_x.vat_amount == Decimal("0.00")

    # 2. Negocio activa perfil como MONOTRIBUTISTA -> Emite siempre FACTURA_C
    fiscal_service.update_profile(
        UpdateFiscalProfileDto(
            is_fiscal_enabled=True,
            business_name="Distribuidora Lencina",
            cuit="20123456786",
            tax_condition=TaxCondition.MONOTRIBUTO,
            point_of_sale=1,
        )
    )
    order_c = sales_service.create_sale_order(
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
    assert order_c.invoice_type == ArgentineInvoiceType.FACTURA_C
    assert order_c.vat_amount == Decimal("0.00")

    # 3. Negocio pasa a RESPONSABLE INSCRIPTO:
    #    - A Consumidor Final -> FACTURA_B (IVA contenido = $210 sobre $1210)
    #    - A Responsable Inscripto -> FACTURA_A (Neto $1000 + IVA $210 = $1210)
    fiscal_service.update_profile(
        UpdateFiscalProfileDto(
            is_fiscal_enabled=True,
            business_name="Distribuidora Mayorista SRL",
            cuit="30-71234567-1",
            tax_condition=TaxCondition.RESPONSABLE_INSCRIPTO,
            point_of_sale=2,
        )
    )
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
    assert order_b.net_amount == Decimal("1000.00")
    assert order_b.vat_amount == Decimal("210.00")

    cust_ri = sales_service.create_customer(
        CreateCustomerDto(
            name="Supermercado Centro SA",
            tax_id="30712345671",
            tax_condition=TaxCondition.RESPONSABLE_INSCRIPTO,
        )
    )
    order_a = sales_service.create_sale_order(
        CreateSaleOrderDto(
            customer_id=cust_ri.id,
            lines=[
                CreateSaleOrderLineDto(
                    product_id=prod.id, quantity=1, unit_price=Decimal("1210.00")
                )
            ],
        ),
        actor_id=actor_id,
    )
    assert order_a.invoice_type == ArgentineInvoiceType.FACTURA_A
    assert order_a.net_amount == Decimal("1000.00")
    assert order_a.vat_amount == Decimal("210.00")
    assert order_a.customer_tax_id == "30-71234567-1"
