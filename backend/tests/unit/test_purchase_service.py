"""Pruebas unitarias de Proveedores y Pedidos de Compra conectados a Stock y Cajas (HU-02)."""

from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.application.dtos.purchase_dto import (
    CreatePurchaseOrderDto,
    CreatePurchaseOrderLineDto,
    CreateSupplierDto,
    RegisterPurchasePaymentDto,
    RenameSupplierDto,
)
from app.application.services.purchase_service import PurchaseService
from app.domain.entities.cash import CashAccount
from app.domain.entities.catalog import Product
from app.domain.entities.purchases import PurchaseOrder, Supplier
from app.domain.enums import CashAccountType, OrderDeliveryStatus, PaymentStatus
from app.domain.exceptions import (
    BusinessRuleViolationError,
    DuplicateEntityError,
    NotFoundError,
)
from tests.unit.test_cash_service import (
    InMemoryCashAccountRepository,
    InMemoryCashMovementRepository,
)
from tests.unit.test_catalog_service import (
    InMemoryProductRepository,
    InMemoryStockMovementRepository,
)


class InMemorySupplierRepository:
    def __init__(self) -> None:
        self._items: dict[UUID, Supplier] = {}

    def get_by_id(self, supplier_id: UUID) -> Supplier | None:
        return self._items.get(supplier_id)

    def get_by_name(self, name: str) -> Supplier | None:
        target = name.strip().lower()
        return next((s for s in self._items.values() if s.name.lower() == target), None)

    def list_all(self) -> list[Supplier]:
        return list(self._items.values())

    def save(self, supplier: Supplier) -> Supplier:
        self._items[supplier.id] = supplier
        return supplier


class InMemoryPurchaseOrderRepository:
    def __init__(self) -> None:
        self._items: dict[UUID, PurchaseOrder] = {}

    def get_by_id(self, order_id: UUID) -> PurchaseOrder | None:
        return self._items.get(order_id)

    def list_all(
        self,
        supplier_id: UUID | None = None,
        delivery_status: OrderDeliveryStatus | None = None,
    ) -> list[PurchaseOrder]:
        res = list(self._items.values())
        if supplier_id is not None:
            res = [o for o in res if o.supplier_id == supplier_id]
        if delivery_status is not None:
            res = [o for o in res if o.delivery_status == delivery_status]
        return res

    def save(self, order: PurchaseOrder, commit: bool = True) -> PurchaseOrder:
        _ = commit
        self._items[order.id] = order
        return order


def build_purchase_context() -> tuple[
    PurchaseService,
    InMemoryProductRepository,
    InMemoryStockMovementRepository,
    InMemoryCashAccountRepository,
    InMemoryCashMovementRepository,
]:
    prod_repo = InMemoryProductRepository()
    stock_mov_repo = InMemoryStockMovementRepository()
    cash_acc_repo = InMemoryCashAccountRepository()
    cash_mov_repo = InMemoryCashMovementRepository()
    service = PurchaseService(
        supplier_repo=InMemorySupplierRepository(),
        order_repo=InMemoryPurchaseOrderRepository(),
        product_repo=prod_repo,
        stock_movement_repo=stock_mov_repo,
        cash_account_repo=cash_acc_repo,
        cash_movement_repo=cash_mov_repo,
    )
    return service, prod_repo, stock_mov_repo, cash_acc_repo, cash_mov_repo


def test_purchase_order_lifecycle_updates_cost_adds_stock_on_delivery_and_debits_cash() -> None:
    service, prod_repo, stock_mov_repo, cash_acc_repo, cash_mov_repo = build_purchase_context()
    actor_id = uuid4()

    supplier = service.create_supplier(CreateSupplierDto(name="Arcor Mayorista"))
    with pytest.raises(DuplicateEntityError):
        service.create_supplier(CreateSupplierDto(name="arcor mayorista"))

    renamed = service.rename_supplier(
        supplier.id, RenameSupplierDto(name="Distribuidora Arcor")
    )
    assert renamed.name == "Distribuidora Arcor"

    prod = prod_repo.save(
        Product(
            code="1",
            name="Alfajor Triple",
            cost_price_1=Decimal("500.00"),
            margin_percent=Decimal("30.00"),
            sale_price=Decimal("650.00"),
            current_stock=10,
        )
    )
    caja = cash_acc_repo.save(
        CashAccount(
            name="Caja (Efectivo)",
            account_type=CashAccountType.CASH,
            current_balance=Decimal("20000.00"),
        )
    )

    # 1. Crear pedido de compra: 20 unidades a nuevo costo $600 (actualiza costo y precio venta)
    order = service.create_purchase_order(
        CreatePurchaseOrderDto(
            supplier_id=supplier.id,
            lines=[
                CreatePurchaseOrderLineDto(
                    product_id=prod.id,
                    quantity=20,
                    unit_cost=Decimal("600.00"),
                )
            ],
            update_product_costs=True,
            recalculate_sale_prices=True,
            notes="Encargue semanal",
        ),
        actor_id=actor_id,
    )
    assert order.delivery_status == OrderDeliveryStatus.CONFIRMED
    assert order.payment_status == PaymentStatus.PENDING
    assert order.total_amount == Decimal("12000.00")
    assert order.remaining_amount == Decimal("12000.00")

    # El stock TODAVIA sigue en 10 (no entregado), pero el costo 1 y precio sugerido se actualizaron
    updated_prod = prod_repo.get_by_id(prod.id)
    assert updated_prod is not None
    assert updated_prod.current_stock == 10
    assert updated_prod.cost_price_1 == Decimal("600.00")
    assert updated_prod.sale_price == Decimal("780.00")

    # 2. Pago parcial por adelantado de $5.000 desde Caja (Efectivo)
    after_partial = service.register_order_payment(
        order.id,
        RegisterPurchasePaymentDto(
            cash_account_id=caja.id,
            amount=Decimal("5000.00"),
            description="Seña transferencia",
        ),
        actor_id=actor_id,
    )
    assert after_partial.payment_status == PaymentStatus.PARTIAL
    assert after_partial.paid_amount == Decimal("5000.00")
    assert after_partial.remaining_amount == Decimal("7000.00")
    assert cash_acc_repo.get_by_id(caja.id).current_balance == Decimal("15000.00")
    assert len(cash_mov_repo.list_all()) == 1

    # No se puede cancelar un pedido que ya tiene pagos
    with pytest.raises(BusinessRuleViolationError):
        service.cancel_order(order.id)

    # 3. Llega la mercaderia -> pasa a ENTREGADO y suma +20 al stock (10 -> 30)
    delivered = service.mark_order_delivered(order.id, actor_id=actor_id)
    assert delivered.delivery_status == OrderDeliveryStatus.DELIVERED
    assert prod_repo.get_by_id(prod.id).current_stock == 30
    assert len(stock_mov_repo.list_by_product(prod.id)) == 1

    # No se puede entregar dos veces
    with pytest.raises(BusinessRuleViolationError):
        service.mark_order_delivered(order.id, actor_id=actor_id)

    # 4. Pagar el saldo restante ($7.000) -> pasa a PAID
    with pytest.raises(BusinessRuleViolationError):
        service.register_order_payment(
            order.id,
            RegisterPurchasePaymentDto(cash_account_id=caja.id, amount=Decimal("8000.00")),
            actor_id=actor_id,
        )

    paid_order = service.register_order_payment(
        order.id,
        RegisterPurchasePaymentDto(cash_account_id=caja.id, amount=Decimal("7000.00")),
        actor_id=actor_id,
    )
    assert paid_order.payment_status == PaymentStatus.PAID
    assert paid_order.remaining_amount == Decimal("0.00")
    assert cash_acc_repo.get_by_id(caja.id).current_balance == Decimal("8000.00")


def test_cancel_unpaid_purchase_order_and_error_cases() -> None:
    service, prod_repo, _, _, _ = build_purchase_context()
    actor_id = uuid4()

    sup = service.create_supplier(CreateSupplierDto(name="Proveedor Bebidas"))
    prod = prod_repo.save(Product(code="2", name="Gaseosa", cost_price_1=Decimal("1000")))

    order = service.create_purchase_order(
        CreatePurchaseOrderDto(
            supplier_id=sup.id,
            lines=[
                CreatePurchaseOrderLineDto(
                    product_id=prod.id,
                    quantity=12,
                    unit_cost=Decimal("1000"),
                )
            ],
        ),
        actor_id=actor_id,
    )
    cancelled = service.cancel_order(order.id)
    assert cancelled.delivery_status == OrderDeliveryStatus.CANCELLED
    assert len(service.list_purchase_orders(supplier_id=sup.id)) == 1

    with pytest.raises(NotFoundError):
        service.get_purchase_order(uuid4())
