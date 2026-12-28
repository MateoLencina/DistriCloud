"""Contratos de persistencia para Proveedores y Pedidos de Compra."""

from typing import Protocol
from uuid import UUID

from app.domain.entities.purchases import PurchaseOrder, Supplier
from app.domain.enums import OrderDeliveryStatus


class SupplierRepository(Protocol):
    def get_by_id(self, supplier_id: UUID) -> Supplier | None: ...

    def get_by_name(self, name: str) -> Supplier | None: ...

    def list_all(self) -> list[Supplier]: ...

    def save(self, supplier: Supplier) -> Supplier: ...

    def has_active_orders(self, supplier_id: UUID) -> bool: ...

    def delete(self, supplier_id: UUID) -> None: ...


class PurchaseOrderRepository(Protocol):
    def get_by_id(self, order_id: UUID) -> PurchaseOrder | None: ...

    def next_order_number(self) -> str: ...

    def list_all(
        self,
        supplier_id: UUID | None = None,
        delivery_status: OrderDeliveryStatus | None = None,
    ) -> list[PurchaseOrder]: ...

    def save(self, order: PurchaseOrder, commit: bool = True) -> PurchaseOrder: ...
