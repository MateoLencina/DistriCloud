"""Pruebas unitarias de ReportsService para los 5 informes gerenciales (HU-07)."""

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest

from app.application.dtos.cash_dto import (
    CreateCashAccountDto,
    CreateExpenseCategoryDto,
    RegisterExpenseDto,
    RegisterIncomeDto,
    TransferBetweenAccountsDto,
)
from app.application.dtos.purchase_dto import (
    CreatePurchaseOrderDto,
    CreatePurchaseOrderLineDto,
    CreateSupplierDto,
)
from app.application.dtos.sales_dto import (
    CreateCustomerDto,
    CreateSaleOrderDto,
    CreateSaleOrderLineDto,
    RegisterSalePaymentDto,
)
from app.application.services.cash_service import CashService
from app.application.services.purchase_service import PurchaseService
from app.application.services.reports_service import ReportsService
from app.application.services.sales_service import SalesService
from app.domain.entities.catalog import Product
from app.domain.enums import CashAccountType
from app.domain.exceptions import BusinessRuleViolationError
from tests.unit.test_cash_service import (
    InMemoryCashAccountRepository,
    InMemoryCashMovementRepository,
    InMemoryExpenseCategoryRepository,
)
from tests.unit.test_catalog_service import (
    InMemoryProductRepository,
    InMemoryStockMovementRepository,
)
from tests.unit.test_purchase_service import (
    InMemoryPurchaseOrderRepository,
    InMemorySupplierRepository,
)
from tests.unit.test_sales_service import (
    InMemoryCustomerRepository,
    InMemorySaleOrderRepository,
)


def test_management_report_computes_net_profit_receivables_cash_stock_and_rankings() -> None:
    actor_id = uuid4()

    prod_repo = InMemoryProductRepository()
    stock_mov_repo = InMemoryStockMovementRepository()
    cust_repo = InMemoryCustomerRepository()
    sale_repo = InMemorySaleOrderRepository()
    sup_repo = InMemorySupplierRepository()
    purch_repo = InMemoryPurchaseOrderRepository()
    cash_acc_repo = InMemoryCashAccountRepository()
    exp_cat_repo = InMemoryExpenseCategoryRepository()
    cash_mov_repo = InMemoryCashMovementRepository()

    cash_service = CashService(cash_acc_repo, exp_cat_repo, cash_mov_repo)
    purchase_service = PurchaseService(
        sup_repo, purch_repo, prod_repo, stock_mov_repo, cash_acc_repo, cash_mov_repo
    )
    sales_service = SalesService(
        cust_repo, sale_repo, prod_repo, stock_mov_repo, cash_acc_repo, cash_mov_repo
    )
    reports_service = ReportsService(
        product_repo=prod_repo,
        customer_repo=cust_repo,
        sale_order_repo=sale_repo,
        supplier_repo=sup_repo,
        purchase_order_repo=purch_repo,
        cash_account_repo=cash_acc_repo,
        expense_category_repo=exp_cat_repo,
        cash_movement_repo=cash_mov_repo,
    )

    # 1. Inicializar cajas explícitamente (#52: 0 cuentas predefinidas) y productos
    caja = cash_service.create_account(
        CreateCashAccountDto(name="Caja Efectivo", account_type=CashAccountType.CASH)
    )
    cuenta_1 = cash_service.create_account(
        CreateCashAccountDto(name="Mercado Pago", account_type=CashAccountType.DIGITAL_WALLET)
    )
    nafta_cat = cash_service.create_expense_category(CreateExpenseCategoryDto(name="Nafta"))

    p1 = prod_repo.save(
        Product(
            code="1",
            name="Alfajor Triple",
            cost_price_1=Decimal("600.00"),
            sale_price=Decimal("1000.00"),
            current_stock=20,
        )
    )
    prod_repo.save(
        Product(
            code="2",
            name="Chicle Menta",
            cost_price_1=Decimal("100.00"),
            sale_price=Decimal("200.00"),
            current_stock=-2,
        )
    )

    # 2. Compra impaga a proveedor por $5000
    sup = purchase_service.create_supplier(CreateSupplierDto(name="Arcor"))
    purchase_service.create_purchase_order(
        CreatePurchaseOrderDto(
            supplier_id=sup.id,
            lines=[
                CreatePurchaseOrderLineDto(
                    product_id=p1.id, quantity=10, unit_cost=Decimal("500.00")
                )
            ],
            update_product_costs=False,
        ),
        actor_id=actor_id,
    )

    # 3. Venta entregada: 10 u. de Alfajor a $1000 = $10000 (Costo historico = $6000, Bruta = $4000)
    #    Cobro parcial de $3000 -> Queda debiendo $7000 en Cta. Cte.
    cust = sales_service.create_customer(CreateCustomerDto(name="Kiosco Centro"))
    sale = sales_service.create_sale_order(
        CreateSaleOrderDto(
            customer_id=cust.id,
            lines=[
                CreateSaleOrderLineDto(
                    product_id=p1.id, quantity=10, unit_price=Decimal("1000.00")
                )
            ],
        ),
        actor_id=actor_id,
    )
    sales_service.mark_order_delivered(sale.id, actor_id=actor_id)
    sales_service.register_order_payment(
        sale.id,
        RegisterSalePaymentDto(cash_account_id=caja.id, amount=Decimal("3000.00")),
        actor_id=actor_id,
    )

    # 4. Ingreso manual $1000 + Gasto operativo $1200 en Nafta + Transferencia interna $500
    cash_service.register_income(
        RegisterIncomeDto(cash_account_id=caja.id, amount=Decimal("1000.00")),
        actor_id=actor_id,
    )
    cash_service.register_expense(
        RegisterExpenseDto(
            cash_account_id=caja.id,
            expense_category_id=nafta_cat.id,
            amount=Decimal("1200.00"),
        ),
        actor_id=actor_id,
    )
    cash_service.transfer_between_accounts(
        TransferBetweenAccountsDto(
            from_account_id=caja.id,
            to_account_id=cuenta_1.id,
            amount=Decimal("500.00"),
        ),
        actor_id=actor_id,
    )

    report = reports_service.get_management_report()

    # RF-15: Ganancia Neta = 10000 (Ventas) - 6000 (Costo) - 1200 (Gastos) = $2800
    assert report.profit.delivered_sales_revenue == Decimal("10000.00")
    assert report.profit.cost_of_goods_sold == Decimal("6000.00")
    assert report.profit.gross_profit == Decimal("4000.00")
    assert report.profit.gross_markup_percent == Decimal("66.67")
    assert report.profit.gross_margin_percent == Decimal("40.00")
    assert report.profit.operating_expenses == Decimal("1200.00")
    assert report.profit.net_profit == Decimal("2800.00")
    assert report.profit.net_profit_percent == Decimal("28.00")
    assert report.profit.expenses_by_category[0].category_name == "Nafta"

    # RF-14: Clientes nos deben $7000, nosotros debemos $5000 a Arcor -> Posicion neta +$2000
    assert report.credit_balances.total_receivable_from_customers == Decimal("7000.00")
    assert report.credit_balances.total_payable_to_suppliers == Decimal("5000.00")
    assert report.credit_balances.net_credit_position == Decimal("2000.00")

    # RF-16: Transferencia interna ($500) NO infla ingresos ($4000) ni egresos ($1200)
    assert report.cash_flow.period_inflows == Decimal("4000.00")
    assert report.cash_flow.period_outflows == Decimal("1200.00")
    assert report.cash_flow.total_cash_balance == Decimal("2800.00")

    # RF-17: Quedan 10 u. de Alfajor (costo $6000, venta $10000) -> Margen s/venta = 40.00%
    assert report.stock_valuation.total_positive_units == 10
    assert report.stock_valuation.valuation_at_cost == Decimal("6000.00")
    assert report.stock_valuation.valuation_at_sale_price == Decimal("10000.00")
    assert report.stock_valuation.potential_margin_percent == Decimal("40.00")
    assert len(report.stock_valuation.attention_products) == 1
    assert report.stock_valuation.attention_products[0].alert_type == "NEGATIVE_RECOUNT"

    # RF-18: Rankings (Margen s/venta = 4000 / 10000 = 40.00%)
    assert report.rankings.top_products[0].units_sold == 10
    assert report.rankings.top_products[0].profit_margin_percent == Decimal("40.00")
    assert report.rankings.top_customers[0].customer_name == "Kiosco Centro"

    with pytest.raises(BusinessRuleViolationError):
        reports_service.get_management_report(
            start_date=date(2026, 12, 31),
            end_date=date(2026, 12, 1),
        )
