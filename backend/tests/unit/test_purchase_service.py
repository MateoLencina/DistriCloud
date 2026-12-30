"""Pruebas unitarias de Proveedores y Pedidos de Compra, acciones masivas y filtros (#15)."""

from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.application.dtos.purchase_dto import (
    BatchPurchaseOrderIdsDto,
    BatchPurchasePaymentDto,
    CreatePurchaseOrderDto,
    CreatePurchaseOrderLineDto,
    CreateSupplierDto,
    RegisterPurchasePaymentDto,
    RenameSupplierDto,
)
from app.application.services.purchase_service import PurchaseService
from app.domain.entities.cash import CashAccount
from app.domain.entities.catalog import Product
from app.domain.entities.promotions import today_argentina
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
    InMemoryExpenseCategoryRepository,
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

    def has_active_orders(self, supplier_id: UUID) -> bool:
        _ = supplier_id
        return False

    def delete(self, supplier_id: UUID) -> None:
        self._items.pop(supplier_id, None)


class InMemoryPurchaseOrderRepository:
    def __init__(self) -> None:
        self._items: dict[UUID, PurchaseOrder] = {}
        self._seq = 0

    def get_by_id(self, order_id: UUID) -> PurchaseOrder | None:
        return self._items.get(order_id)

    def next_order_number(self, prefix: str = "P") -> str:
        self._seq += 1
        return f"{prefix}{self._seq:05d}"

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
        if not order.order_number:
            order.order_number = self.next_order_number()
        self._items[order.id] = order
        return order

    def delete(self, order_id: UUID, commit: bool = True) -> None:
        _ = commit
        self._items.pop(order_id, None)

    def commit(self) -> None:
        return None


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
        expense_category_repo=InMemoryExpenseCategoryRepository(),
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

    # 1. Crear pedido de compra: nace en DRAFT con número P00001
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
    assert order.order_number == "P00001"
    assert order.delivery_status == OrderDeliveryStatus.DRAFT
    assert order.payment_status == PaymentStatus.PENDING
    assert order.total_amount == Decimal("12000.00")

    # Confirmar pedido (DRAFT -> CONFIRMED): el stock TODAVIA sigue en 10
    confirmed = service.confirm_order(order.id)
    assert confirmed.delivery_status == OrderDeliveryStatus.CONFIRMED

    updated_prod = prod_repo.get_by_id(prod.id)
    assert updated_prod is not None
    assert updated_prod.current_stock == 10
    assert updated_prod.cost_price_1 == Decimal("600.00")
    # Sugerido $600 * 1.30 = $780 (entre $65 y $99) -> redondea comercialmente a $800.00 (#54)
    assert updated_prod.sale_price == Decimal("800.00")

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
    assert cash_mov_repo.list_all()[0].expense_category_id is not None
    assert cash_mov_repo.list_all()[0].amount == Decimal("5000.00")

    with pytest.raises(BusinessRuleViolationError):
        service.cancel_order(order.id)

    # 3. Llega la mercaderia -> pasa a ENTREGADO y suma +20 al stock (10 -> 30)
    delivered = service.mark_order_delivered(order.id, actor_id=actor_id)
    assert delivered.delivery_status == OrderDeliveryStatus.DELIVERED
    assert prod_repo.get_by_id(prod.id).current_stock == 30
    assert len(stock_mov_repo.list_by_product(prod.id)) == 1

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


def test_purchase_batch_operations_and_filters() -> None:
    service, prod_repo, stock_mov_repo, cash_acc_repo, _ = build_purchase_context()
    actor_id = uuid4()

    sup = service.create_supplier(CreateSupplierDto(name="Proveedor Bebidas"))
    prod = prod_repo.save(
        Product(code="2", name="Gaseosa Cola", cost_price_1=Decimal("1000"), current_stock=5)
    )
    caja = cash_acc_repo.save(
        CashAccount(
            name="Caja",
            account_type=CashAccountType.CASH,
            current_balance=Decimal("50000.00"),
        )
    )

    o1 = service.create_purchase_order(
        CreatePurchaseOrderDto(
            supplier_id=sup.id,
            lines=[
                CreatePurchaseOrderLineDto(
                    product_id=prod.id, quantity=10, unit_cost=Decimal("1000")
                )
            ],
        ),
        actor_id=actor_id,
    )
    o2 = service.create_purchase_order(
        CreatePurchaseOrderDto(
            supplier_id=sup.id,
            lines=[
                CreatePurchaseOrderLineDto(
                    product_id=prod.id, quantity=6, unit_cost=Decimal("1000")
                )
            ],
            notes="Urgente",
        ),
        actor_id=actor_id,
    )
    o3 = service.create_purchase_order(
        CreatePurchaseOrderDto(
            supplier_id=sup.id,
            lines=[
                CreatePurchaseOrderLineDto(
                    product_id=prod.id, quantity=4, unit_cost=Decimal("1000")
                )
            ],
        ),
        actor_id=actor_id,
    )
    assert (o1.order_number, o2.order_number, o3.order_number) == ("P00001", "P00002", "P00003")
    cancelled_o3 = service.cancel_order(o3.id)
    assert cancelled_o3.remaining_amount == Decimal("0.00")

    # Confirmacion masiva de o1 y o2 -> stock NO cambia aun (sigue en 5)
    conf_res = service.batch_confirm_orders(BatchPurchaseOrderIdsDto(order_ids=[o1.id, o2.id]))
    assert conf_res.processed_count == 2
    assert prod_repo.get_by_id(prod.id).current_stock == 5

    # Entrega masiva de o1 (+10) y o2 (+6) sobre el mismo producto -> stock pasa de 5 a 21
    deliv_res = service.batch_deliver_orders(
        BatchPurchaseOrderIdsDto(order_ids=[o1.id, o2.id]), actor_id=actor_id
    )
    assert deliv_res.processed_count == 2
    assert prod_repo.get_by_id(prod.id).current_stock == 21
    assert len(stock_mov_repo.list_by_product(prod.id)) == 2

    # Si se vuelve a ejecutar entrega masiva sobre ya entregados, no duplica stock
    repeat_deliv = service.batch_deliver_orders(
        BatchPurchaseOrderIdsDto(order_ids=[o1.id, o2.id]), actor_id=actor_id
    )
    assert repeat_deliv.processed_count == 0
    assert prod_repo.get_by_id(prod.id).current_stock == 21

    # Pago masivo de o1 ($10000) y o2 ($6000) -> saldo Caja 50000 - 16000 = 34000
    pay_res = service.batch_pay_orders(
        BatchPurchasePaymentDto(
            order_ids=[o1.id, o2.id],
            cash_account_id=caja.id,
            description="Transferencia lote",
        ),
        actor_id=actor_id,
    )
    assert pay_res.processed_count == 2
    assert cash_acc_repo.get_by_id(caja.id).current_balance == Decimal("34000.00")

    # Por defecto los pedidos cancelados NO aparecen en el listado operativo
    today = today_argentina()
    assert len(service.list_purchase_orders()) == 2
    assert len(service.list_purchase_orders(payment_status=PaymentStatus.PAID)) == 2
    assert len(service.list_purchase_orders(search="P00002")) == 1
    assert len(service.list_purchase_orders(search="Urgente")) == 1
    assert len(service.list_purchase_orders(start_date=today, end_date=today)) == 2
    assert len(service.list_purchase_orders(exclude_cancelled=False)) == 3

    with pytest.raises(NotFoundError):
        service.get_purchase_order(uuid4())


def test_purchase_updates_cost_1_or_cost_2_using_discounted_net_unit_cost() -> None:
    service, prod_repo, _, _, _ = build_purchase_context()
    actor_id = uuid4()

    sup_main = service.create_supplier(CreateSupplierDto(name="Proveedor Principal"))
    sup_sec = service.create_supplier(CreateSupplierDto(name="Proveedor Secundario"))
    prod = prod_repo.save(
        Product(
            code="500",
            name="Aceite Girasol 900ml",
            cost_price_1=Decimal("1000.00"),
            cost_price_2=None,
            margin_percent=Decimal("30.00"),
            sale_price=Decimal("1300.00"),
            current_stock=12,
        )
    )

    # 1. Factura proveedor principal: $1000 con 15% dto. línea ($850) y 10% dto. global -> $765.00
    # Con recálculo de venta: $765 * 1.30 = $994.50 (~$995, entre $65 y $99) -> redondea a $1000.00
    service.create_purchase_order(
        CreatePurchaseOrderDto(
            supplier_id=sup_main.id,
            lines=[
                CreatePurchaseOrderLineDto(
                    product_id=prod.id,
                    quantity=10,
                    unit_cost=Decimal("1000.00"),
                    discount_percent=Decimal("15.00"),
                )
            ],
            global_discount_percent=Decimal("10.00"),
            cost_update_target="COST_1",
            recalculate_sale_prices=True,
        ),
        actor_id=actor_id,
    )
    after_main = prod_repo.get_by_id(prod.id)
    assert after_main is not None
    assert after_main.cost_price_1 == Decimal("765.00")
    assert after_main.cost_price_2 is None
    assert after_main.sale_price == Decimal("1000.00")

    # 2. Factura proveedor secundario: $900 con 20% dto. línea -> $720.00 impacta en Costo 2
    service.create_purchase_order(
        CreatePurchaseOrderDto(
            supplier_id=sup_sec.id,
            lines=[
                CreatePurchaseOrderLineDto(
                    product_id=prod.id,
                    quantity=5,
                    unit_cost=Decimal("900.00"),
                    discount_percent=Decimal("20.00"),
                )
            ],
            cost_update_target="COST_2",
            recalculate_sale_prices=False,
        ),
        actor_id=actor_id,
    )
    after_sec = prod_repo.get_by_id(prod.id)
    assert after_sec is not None
    assert after_sec.cost_price_1 == Decimal("765.00")
    assert after_sec.cost_price_2 == Decimal("720.00")
    assert after_sec.sale_price == Decimal("1000.00")
