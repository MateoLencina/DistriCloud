"""Pruebas unitarias de Clientes, Pedidos de Venta, acciones masivas y filtros (#15)."""

from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.application.dtos.sales_dto import (
    BatchSaleOrderIdsDto,
    BatchSalePaymentDto,
    CreateCustomerDto,
    CreateSaleOrderDto,
    CreateSaleOrderLineDto,
    RegisterSalePaymentDto,
    UpdateCustomerDto,
)
from app.application.services.sales_service import SalesService
from app.domain.entities.cash import CashAccount
from app.domain.entities.catalog import Product
from app.domain.entities.promotions import today_argentina
from app.domain.entities.sales import Customer, SaleOrder
from app.domain.enums import (
    ArgentineInvoiceType,
    CashAccountType,
    OrderDeliveryStatus,
    PaymentStatus,
)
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

    def has_active_orders(self, customer_id: UUID) -> bool:
        _ = customer_id
        return False

    def delete(self, customer_id: UUID) -> None:
        self._items.pop(customer_id, None)


class InMemorySaleOrderRepository:
    def __init__(self) -> None:
        self._items: dict[UUID, SaleOrder] = {}
        self._seq = 0

    def get_by_id(self, order_id: UUID) -> SaleOrder | None:
        return self._items.get(order_id)

    def next_order_number(self, prefix: str = "S") -> str:
        self._seq += 1
        return f"{prefix}{self._seq:05d}"

    def next_fiscal_voucher_number(self, invoice_type: ArgentineInvoiceType) -> int:
        nums = [
            o.fiscal_voucher_number or 0
            for o in self._items.values()
            if o.invoice_type == invoice_type
        ]
        return (max(nums) if nums else 0) + 1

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
        if not order.order_number:
            order.order_number = self.next_order_number()
        self._items[order.id] = order
        return order

    def delete(self, order_id: UUID, commit: bool = True) -> None:
        _ = commit
        self._items.pop(order_id, None)

    def commit(self) -> None:
        return None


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
    assert order.order_number == "S00001"
    assert order.delivery_status == OrderDeliveryStatus.DRAFT
    assert order.subtotal_amount == Decimal("9000.00")
    assert order.discount_amount == Decimal("500.00")
    assert order.total_amount == Decimal("8500.00")
    assert order.lines[0].unit_cost_snapshot == Decimal("600.00")

    confirmed = service.confirm_order(order.id)
    assert confirmed.delivery_status == OrderDeliveryStatus.CONFIRMED
    assert prod_repo.get_by_id(prod.id).current_stock == 15

    assert service.list_customers()[0].pending_balance == Decimal("8500.00")

    prod.cost_price_1 = Decimal("800.00")
    prod_repo.save(prod)
    assert service.get_sale_order(order.id).lines[0].unit_cost_snapshot == Decimal("600.00")

    delivered = service.mark_order_delivered(order.id, actor_id=actor_id)
    assert delivered.delivery_status == OrderDeliveryStatus.DELIVERED
    assert prod_repo.get_by_id(prod.id).current_stock == 5
    assert len(stock_mov_repo.list_by_product(prod.id)) == 1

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


def test_sale_batch_operations_negative_stock_and_filters() -> None:
    service, prod_repo, stock_mov_repo, cash_acc_repo, _ = build_sales_context()
    actor_id = uuid4()

    cust = service.create_customer(CreateCustomerDto(name="Kiosco Plaza"))
    prod = prod_repo.save(
        Product(code="20", name="Gaseosa", sale_price=Decimal("1500"), current_stock=6)
    )
    caja = cash_acc_repo.save(
        CashAccount(
            name="Caja",
            account_type=CashAccountType.CASH,
            current_balance=Decimal("1000.00"),
        )
    )

    s1 = service.create_sale_order(
        CreateSaleOrderDto(
            customer_id=cust.id,
            lines=[
                CreateSaleOrderLineDto(
                    product_id=prod.id, quantity=5, unit_price=Decimal("1500")
                )
            ],
        ),
        actor_id=actor_id,
    )
    s2 = service.create_sale_order(
        CreateSaleOrderDto(
            customer_id=cust.id,
            lines=[
                CreateSaleOrderLineDto(
                    product_id=prod.id, quantity=3, unit_price=Decimal("1500")
                )
            ],
            notes="Reparto tarde",
        ),
        actor_id=actor_id,
    )
    assert (s1.order_number, s2.order_number) == ("S00001", "S00002")

    # Confirmacion masiva -> stock sigue intacto en 6
    conf = service.batch_confirm_orders(BatchSaleOrderIdsDto(order_ids=[s1.id, s2.id]))
    assert conf.processed_count == 2
    assert prod_repo.get_by_id(prod.id).current_stock == 6

    # Entrega masiva: resta 5 y 3 sobre el mismo producto -> 6 - 8 = -2 (permite negativo)
    deliv = service.batch_deliver_orders(
        BatchSaleOrderIdsDto(order_ids=[s1.id, s2.id]), actor_id=actor_id
    )
    assert deliv.processed_count == 2
    assert prod_repo.get_by_id(prod.id).current_stock == -2
    assert len(stock_mov_repo.list_by_product(prod.id)) == 2

    # Cobro masivo: $7500 + $4500 = $12000 ingresan a Caja ($1000 -> $13000)
    paid = service.batch_pay_orders(
        BatchSalePaymentDto(
            order_ids=[s1.id, s2.id],
            cash_account_id=caja.id,
            description="Cobro reparto",
        ),
        actor_id=actor_id,
    )
    assert paid.processed_count == 2
    assert cash_acc_repo.get_by_id(caja.id).current_balance == Decimal("13000.00")
    assert service.list_customers()[0].pending_balance == Decimal("0.00")

    today = today_argentina()
    s3 = service.create_sale_order(
        CreateSaleOrderDto(
            customer_id=cust.id,
            lines=[
                CreateSaleOrderLineDto(
                    product_id=prod.id, quantity=1, unit_price=Decimal("1500")
                )
            ],
        ),
        actor_id=actor_id,
    )
    cancelled_s3 = service.cancel_order(s3.id)
    assert cancelled_s3.remaining_amount == Decimal("0.00")

    # Por defecto s3 cancelado no aparece en el panel
    assert len(service.list_sale_orders()) == 2
    assert len(service.list_sale_orders(payment_status=PaymentStatus.PAID)) == 2
    assert len(service.list_sale_orders(search="S00002")) == 1
    assert len(service.list_sale_orders(search="Gaseosa")) == 2
    assert len(service.list_sale_orders(start_date=today, end_date=today)) == 2
    assert len(service.list_sale_orders(exclude_cancelled=False)) == 3
