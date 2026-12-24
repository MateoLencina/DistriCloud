"""Casos de uso de Clientes, Pedidos de Venta, Entregas (-Stock) y Cuenta Corriente (HU-04)."""

from decimal import Decimal
from uuid import UUID

from app.application.dtos.sales_dto import (
    CreateCustomerDto,
    CreateSaleOrderDto,
    CustomerResponseDto,
    RegisterSalePaymentDto,
    SaleOrderResponseDto,
    UpdateCustomerDto,
)
from app.application.interfaces.cash_repository import (
    CashAccountRepository,
    CashMovementRepository,
)
from app.application.interfaces.catalog_repository import (
    ProductRepository,
    StockMovementRepository,
)
from app.application.interfaces.sales_repository import (
    CustomerRepository,
    SaleOrderRepository,
)
from app.domain.entities.cash import CashMovement
from app.domain.entities.catalog import Product, StockMovement, quantize_money
from app.domain.entities.sales import Customer, SaleOrder, SaleOrderLine
from app.domain.enums import CashMovementType, OrderDeliveryStatus, StockMovementType
from app.domain.exceptions import DuplicateEntityError, NotFoundError


class SalesService:
    """Orquesta Clientes, Pedidos de Venta con descuentos, entregas (-Stock) y cobros (+Caja)."""

    def __init__(
        self,
        customer_repo: CustomerRepository,
        order_repo: SaleOrderRepository,
        product_repo: ProductRepository,
        stock_movement_repo: StockMovementRepository,
        cash_account_repo: CashAccountRepository,
        cash_movement_repo: CashMovementRepository,
    ) -> None:
        self._customer_repo = customer_repo
        self._order_repo = order_repo
        self._product_repo = product_repo
        self._stock_movement_repo = stock_movement_repo
        self._cash_account_repo = cash_account_repo
        self._cash_movement_repo = cash_movement_repo

    def create_customer(self, dto: CreateCustomerDto) -> CustomerResponseDto:
        clean_name = dto.name.strip()
        if self._customer_repo.get_by_name(clean_name) is not None:
            raise DuplicateEntityError(f"Ya existe un cliente llamado '{clean_name}'.")
        saved = self._customer_repo.save(
            Customer(
                name=clean_name,
                address=dto.address,
                phone=dto.phone,
                email=dto.email,
            )
        )
        return CustomerResponseDto.from_entity(saved, pending_balance=Decimal("0.00"))

    def update_customer(
        self, customer_id: UUID, dto: UpdateCustomerDto
    ) -> CustomerResponseDto:
        customer = self._require_customer(customer_id)
        clean_name = dto.name.strip()
        by_name = self._customer_repo.get_by_name(clean_name)
        if by_name is not None and by_name.id != customer.id:
            raise DuplicateEntityError(f"Ya existe otro cliente llamado '{clean_name}'.")

        customer.update_details(
            name=clean_name,
            address=dto.address,
            phone=dto.phone,
            email=dto.email,
        )
        saved = self._customer_repo.save(customer)
        balance = self._calculate_customer_pending_balance(saved.id)
        return CustomerResponseDto.from_entity(saved, pending_balance=balance)

    def list_customers(self) -> list[CustomerResponseDto]:
        all_orders = self._order_repo.list_all()
        balances: dict[UUID, Decimal] = {}
        for order in all_orders:
            if order.delivery_status != OrderDeliveryStatus.CANCELLED:
                prev = balances.get(order.customer_id, Decimal("0.00"))
                balances[order.customer_id] = quantize_money(prev + order.remaining_amount)

        return [
            CustomerResponseDto.from_entity(
                c, pending_balance=balances.get(c.id, Decimal("0.00"))
            )
            for c in self._customer_repo.list_all()
        ]

    def create_sale_order(
        self, dto: CreateSaleOrderDto, actor_id: UUID
    ) -> SaleOrderResponseDto:
        customer = self._require_customer(dto.customer_id)

        products_info: dict[UUID, tuple[str, str]] = {}
        order_lines: list[SaleOrderLine] = []

        for line_dto in dto.lines:
            product = self._require_product(line_dto.product_id)
            products_info[product.id] = (product.code, product.name)
            order_lines.append(
                SaleOrderLine(
                    product_id=product.id,
                    quantity=line_dto.quantity,
                    unit_price=line_dto.unit_price,
                    discount_percent=line_dto.discount_percent,
                    unit_cost_snapshot=product.cost_price_1,
                )
            )

        order = SaleOrder(
            customer_id=customer.id,
            lines=order_lines,
            created_by_id=actor_id,
            global_discount_percent=dto.global_discount_percent,
            global_discount_amount=dto.global_discount_amount,
            notes=dto.notes,
        )
        saved = self._order_repo.save(order, commit=True)
        return SaleOrderResponseDto.from_entity(
            saved,
            customer_name=customer.name,
            products_info=products_info,
        )

    def mark_order_delivered(
        self, order_id: UUID, actor_id: UUID
    ) -> SaleOrderResponseDto:
        """Valida stock suficiente (RN-05), descuenta unidades + Kardex y marca DELIVERED (ACID)."""
        order = self._require_order(order_id)
        customer = self._require_customer(order.customer_id)

        order.mark_delivered()
        products_info: dict[UUID, tuple[str, str]] = {}

        # Agrupar validacion y descuento real sobre cada producto en la misma transaccion
        loaded_products: dict[UUID, Product] = {}
        for line in order.lines:
            product = loaded_products.get(line.product_id) or self._require_product(
                line.product_id
            )
            loaded_products[product.id] = product
            resulting_stock = product.apply_stock_delta(-line.quantity)
            self._product_repo.save(product, commit=False)
            self._stock_movement_repo.save(
                StockMovement(
                    product_id=product.id,
                    movement_type=StockMovementType.SALE_DELIVERY,
                    quantity_delta=-line.quantity,
                    resulting_stock=resulting_stock,
                    created_by_id=actor_id,
                    notes=f"Entrega Pedido de Venta ({customer.name})",
                ),
                commit=False,
            )
            products_info[product.id] = (product.code, product.name)

        saved_order = self._order_repo.save(order, commit=True)
        return SaleOrderResponseDto.from_entity(
            saved_order,
            customer_name=customer.name,
            products_info=products_info,
        )

    def cancel_order(self, order_id: UUID) -> SaleOrderResponseDto:
        order = self._require_order(order_id)
        customer = self._require_customer(order.customer_id)
        order.cancel()
        saved = self._order_repo.save(order, commit=True)
        return self._to_response_dto(saved, customer_name=customer.name)

    def register_order_payment(
        self,
        order_id: UUID,
        dto: RegisterSalePaymentDto,
        actor_id: UUID,
    ) -> SaleOrderResponseDto:
        """Registra cobro parcial o total ingresando dinero en la cuenta de Caja elegida (ACID)."""
        order = self._require_order(order_id)
        customer = self._require_customer(order.customer_id)
        account = self._cash_account_repo.get_by_id(dto.cash_account_id)
        if account is None:
            raise NotFoundError("La caja o cuenta seleccionada no existe.")

        order.register_payment(dto.amount)
        resulting_balance = account.credit(dto.amount)

        self._cash_account_repo.save(account, commit=False)
        clean_desc = dto.description.strip() if dto.description else ""
        note_detail = f" - {clean_desc}" if clean_desc else ""
        self._cash_movement_repo.save(
            CashMovement(
                cash_account_id=account.id,
                movement_type=CashMovementType.CUSTOMER_PAYMENT,
                amount=dto.amount,
                resulting_balance=resulting_balance,
                created_by_id=actor_id,
                sale_order_id=order.id,
                description=f"Cobro venta a {customer.name}{note_detail}",
            ),
            commit=False,
        )
        saved_order = self._order_repo.save(order, commit=True)
        return self._to_response_dto(saved_order, customer_name=customer.name)

    def get_sale_order(self, order_id: UUID) -> SaleOrderResponseDto:
        order = self._require_order(order_id)
        customer = self._require_customer(order.customer_id)
        return self._to_response_dto(order, customer_name=customer.name)

    def list_sale_orders(
        self,
        customer_id: UUID | None = None,
        delivery_status: OrderDeliveryStatus | None = None,
    ) -> list[SaleOrderResponseDto]:
        customers_map = {c.id: c.name for c in self._customer_repo.list_all()}
        products_info = {p.id: (p.code, p.name) for p in self._product_repo.list_all()}
        orders = self._order_repo.list_all(
            customer_id=customer_id,
            delivery_status=delivery_status,
        )
        return [
            SaleOrderResponseDto.from_entity(
                o,
                customer_name=customers_map.get(o.customer_id, "Cliente"),
                products_info=products_info,
            )
            for o in orders
        ]

    def _calculate_customer_pending_balance(self, customer_id: UUID) -> Decimal:
        orders = self._order_repo.list_all(customer_id=customer_id)
        total_pending = sum(
            (
                o.remaining_amount
                for o in orders
                if o.delivery_status != OrderDeliveryStatus.CANCELLED
            ),
            Decimal("0.00"),
        )
        return quantize_money(total_pending)

    def _to_response_dto(
        self, order: SaleOrder, customer_name: str
    ) -> SaleOrderResponseDto:
        products_info: dict[UUID, tuple[str, str]] = {}
        for line in order.lines:
            prod = self._product_repo.get_by_id(line.product_id)
            if prod is not None:
                products_info[prod.id] = (prod.code, prod.name)
        return SaleOrderResponseDto.from_entity(
            order,
            customer_name=customer_name,
            products_info=products_info,
        )

    def _require_customer(self, customer_id: UUID) -> Customer:
        customer = self._customer_repo.get_by_id(customer_id)
        if customer is None:
            raise NotFoundError("El cliente seleccionado no existe.")
        return customer

    def _require_product(self, product_id: UUID) -> Product:
        product = self._product_repo.get_by_id(product_id)
        if product is None:
            raise NotFoundError("Uno de los productos del pedido no existe.")
        return product

    def _require_order(self, order_id: UUID) -> SaleOrder:
        order = self._order_repo.get_by_id(order_id)
        if order is None:
            raise NotFoundError("El pedido de venta solicitado no existe.")
        return order
