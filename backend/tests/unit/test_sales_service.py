"""Pruebas unitarias de Clientes, Pedidos de Venta, 3 niveles de descuento y Cuenta Corriente."""

from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.application.dtos.sales_dto import (
    CreateCustomerDto,
    CreateSaleOrderDto,
    CreateSaleOrderLineDto,
    RegisterSalePaymentDto,
    UpdateCustomerDto,
)
from app.application.services.sales_service import SalesService
from app.domain.entities.cash import CashAccount
from app.domain.entities.catalog import Product
from app.domain.entities.sales import Customer, SaleOrder
from app.domain.enums import CashAccountType, OrderDeliveryStatus, PaymentStatus
from app.domain.exceptions import (
    BusinessRuleViolationError,
    DuplicateEntityError,
)
from tests.unit.test_cash_service import (
    InMemoryCashAccountRepository,
    InMemoryCashMovementRepository,
)
from tests.unit.test_catalog_service import (
    InMemoryProductRepository,
    InMemoryStockMovementRepository,
)


class InMemoryCustomerRepository:
    def __init__(self) -> None:
        self._items: dict[UUID, Customer] = {}

    def get_by_id(self, customer_id: UUID) -> Customer | None:
        return self._items.get(customer_id)

    def get_by_name(self, name: str) -> Customer | None:
        target = name.strip().lower()
        return next((c for c in self._items.values() if c.name.lower() == target), None)

    def list_all(self) -> list[Customer]:
        return list(self._items.values())

    def save(self, customer: Customer) -> Customer:
        self._items[customer.id] = customer
        return customer


class InMemorySaleOrderRepository:
    def __init__(self) -> None:
        self._items: dict[UUID, SaleOrder] = {}

    def get_by_id(self, order_id: UUID) -> SaleOrder | None:
        return self._items.get(order_id)

    def list_all(
        self,
        customer_id: UUID | None = None,
        delivery_status: OrderDeliveryStatus | None = None,
    ) -> list[SaleOrder]:
        res = list(self._items.values())
        if customer_id is not None:
            res = [o for o in res if o.customer_id == customer_id]
        if delivery_status is not None:
            res = [o for o in res if o.delivery_status == delivery_status]
        return res

    def save(self, order: SaleOrder, commit: bool = True) -> SaleOrder:
        _ = commit
        self._items[order.id] = order
        return order


def build_sales_context() -> tuple[
    SalesService,
    InMemoryProductRepository,
    InMemoryStockMovementRepository,
    InMemoryCashAccountRepository,
    InMemoryCashMovementRepository,
]:
    prod_repo = InMemoryProductRepository()
    stock_mov_repo = InMemoryStockMovementRepository()
    cash_acc_repo = InMemoryCashAccountRepository()
    cash_mov_repo = InMemoryCashMovementRepository()
    service = SalesService(
        customer_repo=InMemoryCustomerRepository(),
        order_repo=InMemorySaleOrderRepository(),
        product_repo=prod_repo,
        stock_movement_repo=stock_mov_repo,
        cash_account_repo=cash_acc_repo,
        cash_movement_repo=cash_mov_repo,
    )
    return service, prod_repo, stock_mov_repo, cash_acc_repo, cash_mov_repo


def test_sale_order_discounts_cost_snapshot_stock_deduction_and_current_account() -> None:
    service, prod_repo, stock_mov_repo, cash_acc_repo, cash_mov_repo = build_sales_context()
    actor_id = uuid4()

    # 1. Cliente con solo nombre obligatorio, y luego actualizacion con email opcional
    customer = service.create_customer(CreateCustomerDto(name="Kiosco El Sol"))
    with pytest.raises(DuplicateEntityError):
        service.create_customer(CreateCustomerDto(name="kiosco el sol"))

    with pytest.raises(BusinessRuleViolationError):
        service.update_customer(
            customer.id,
            UpdateCustomerDto(name="Kiosco El Sol", email="email-invalido"),
        )

    updated_cust = service.update_customer(
        customer.id,
        UpdateCustomerDto(
            name="Kiosco El Sol",
            address="San Martín 450",
            phone="3442-555111",
            email="KioscoSol@Gmail.com",
        ),
    )
    assert updated_cust.email == "kioscosol@gmail.com"

    prod = prod_repo.save(
        Product(
            code="10",
            name="Alfajor Triple",
            cost_price_1=Decimal("600.00"),
            sale_price=Decimal("1000.00"),
            current_stock=15,
        )
    )
    cuenta_1 = cash_acc_repo.save(
        CashAccount(
            name="Cuenta 1",
            account_type=CashAccountType.DIGITAL_WALLET,
            current_balance=Decimal("5000.00"),
        )
    )

    # 2. Pedido de Venta: 10 u. a $1000 con 10% dto linea (= $9000)
    #    + 5% dto global ($450) + $50 monto fijo (= $500 dto global) -> Total = $8500
    order = service.create_sale_order(
        CreateSaleOrderDto(
            customer_id=customer.id,
            lines=[
                CreateSaleOrderLineDto(
                    product_id=prod.id,
                    quantity=10,
                    unit_price=Decimal("1000.00"),
                    discount_percent=Decimal("10.00"),
                )
            ],
            global_discount_percent=Decimal("5.00"),
            global_discount_amount=Decimal("50.00"),
            notes="Promo por caja",
        ),
        actor_id=actor_id,
    )
    assert order.subtotal_amount == Decimal("9000.00")
    assert order.discount_amount == Decimal("500.00")
    assert order.total_amount == Decimal("8500.00")
    assert order.lines[0].unit_cost_snapshot == Decimal("600.00")

    # Aun sin pagar -> el cliente debe $8500 en Cuenta Corriente
    assert service.list_customers()[0].pending_balance == Decimal("8500.00")

    # 3. Si el costo del producto sube mañana a $800, el snapshot de la venta sigue en $600 (RN-01)
    prod.cost_price_1 = Decimal("800.00")
    prod_repo.save(prod)
    assert service.get_sale_order(order.id).lines[0].unit_cost_snapshot == Decimal("600.00")

    # 4. Entregar pedido -> descuenta 10 u. del stock (15 -> 5) y deja Kardex SALE_DELIVERY
    delivered = service.mark_order_delivered(order.id, actor_id=actor_id)
    assert delivered.delivery_status == OrderDeliveryStatus.DELIVERED
    assert prod_repo.get_by_id(prod.id).current_stock == 5
    assert len(stock_mov_repo.list_by_product(prod.id)) == 1

    # 5. El kiosco entrega un pago parcial de $3500 a Cuenta 1 y queda debiendo $5000
    after_partial = service.register_order_payment(
        order.id,
        RegisterSalePaymentDto(
            cash_account_id=cuenta_1.id,
            amount=Decimal("3500.00"),
            description="Entrega efectivo/MP",
        ),
        actor_id=actor_id,
    )
    assert after_partial.payment_status == PaymentStatus.PARTIAL
    assert after_partial.remaining_amount == Decimal("5000.00")
    assert cash_acc_repo.get_by_id(cuenta_1.id).current_balance == Decimal("8500.00")
    assert len(cash_mov_repo.list_all()) == 1
    assert service.list_customers()[0].pending_balance == Decimal("5000.00")


def test_sale_delivery_allows_negative_stock_when_system_has_fewer_units() -> None:
    service, prod_repo, stock_mov_repo, _, _ = build_sales_context()
    actor_id = uuid4()

    cust = service.create_customer(CreateCustomerDto(name="Kiosco Plaza"))
    # En sistema figuran 6 unidades, pero fisicamente hay y se venden 8 -> queda en -2
    prod = prod_repo.save(
        Product(code="20", name="Gaseosa", sale_price=Decimal("1500"), current_stock=6)
    )

    order = service.create_sale_order(
        CreateSaleOrderDto(
            customer_id=cust.id,
            lines=[
                CreateSaleOrderLineDto(
                    product_id=prod.id,
                    quantity=8,
                    unit_price=Decimal("1500"),
                )
            ],
        ),
        actor_id=actor_id,
    )

    delivered = service.mark_order_delivered(order.id, actor_id=actor_id)
    assert delivered.delivery_status == OrderDeliveryStatus.DELIVERED
    assert prod_repo.get_by_id(prod.id).current_stock == -2
    assert stock_mov_repo.list_by_product(prod.id)[0].resulting_stock == -2
