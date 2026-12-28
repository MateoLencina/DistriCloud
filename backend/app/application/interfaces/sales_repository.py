"""Contratos de persistencia para Clientes (Kioscos) y Pedidos de Venta."""

from typing import Protocol
from uuid import UUID

from app.domain.entities.sales import Customer, SaleOrder
from app.domain.enums import ArgentineInvoiceType, OrderDeliveryStatus


class CustomerRepository(Protocol):
    def get_by_id(self, customer_id: UUID) -> Customer | None: ...

    def get_by_name(self, name: str) -> Customer | None: ...

    def list_all(self) -> list[Customer]: ...

    def save(self, customer: Customer) -> Customer: ...

    def has_active_orders(self, customer_id: UUID) -> bool: ...

    def delete(self, customer_id: UUID) -> None: ...


class SaleOrderRepository(Protocol):
    def get_by_id(self, order_id: UUID) -> SaleOrder | None: ...

    def next_order_number(self) -> str: ...

    def next_fiscal_voucher_number(self, invoice_type: ArgentineInvoiceType) -> int: ...

    def list_all(
        self,
        customer_id: UUID | None = None,
        delivery_status: OrderDeliveryStatus | None = None,
    ) -> list[SaleOrder]: ...

    def save(self, order: SaleOrder, commit: bool = True) -> SaleOrder: ...
