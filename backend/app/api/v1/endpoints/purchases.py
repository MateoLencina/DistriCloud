"""Endpoints REST protegidos para Proveedores y Pedidos de Compra (HU-02, HU-03)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUserDep, PurchaseServiceDep
from app.application.dtos.purchase_dto import (
    CreatePurchaseOrderDto,
    CreateSupplierDto,
    PurchaseOrderResponseDto,
    RegisterPurchasePaymentDto,
    RenameSupplierDto,
    SupplierResponseDto,
)
from app.domain.enums import OrderDeliveryStatus

router = APIRouter(tags=["Suppliers & Purchases"])


@router.get(
    "/suppliers",
    response_model=list[SupplierResponseDto],
    summary="Listar todos los proveedores registrados",
)
def list_suppliers(
    _current_user: CurrentUserDep,
    service: PurchaseServiceDep,
) -> list[SupplierResponseDto]:
    return service.list_suppliers()


@router.post(
    "/suppliers",
    response_model=SupplierResponseDto,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar un nuevo proveedor (únicamente nombre obligatorio)",
)
def create_supplier(
    payload: CreateSupplierDto,
    _current_user: CurrentUserDep,
    service: PurchaseServiceDep,
) -> SupplierResponseDto:
    return service.create_supplier(payload)


@router.put(
    "/suppliers/{supplier_id}",
    response_model=SupplierResponseDto,
    summary="Editar el nombre de un proveedor existente",
)
def rename_supplier(
    supplier_id: UUID,
    payload: RenameSupplierDto,
    _current_user: CurrentUserDep,
    service: PurchaseServiceDep,
) -> SupplierResponseDto:
    return service.rename_supplier(supplier_id, payload)


@router.get(
    "/purchase-orders",
    response_model=list[PurchaseOrderResponseDto],
    summary="Listar pedidos de compra con filtro opcional por proveedor o estado de entrega",
)
def list_purchase_orders(
    _current_user: CurrentUserDep,
    service: PurchaseServiceDep,
    supplier_id: Annotated[UUID | None, Query()] = None,
    delivery_status: Annotated[OrderDeliveryStatus | None, Query()] = None,
) -> list[PurchaseOrderResponseDto]:
    return service.list_purchase_orders(
        supplier_id=supplier_id,
        delivery_status=delivery_status,
    )


@router.post(
    "/purchase-orders",
    response_model=PurchaseOrderResponseDto,
    status_code=status.HTTP_201_CREATED,
    summary="Crear un nuevo pedido de compra en estado CONFIRMADO",
)
def create_purchase_order(
    payload: CreatePurchaseOrderDto,
    current_user: CurrentUserDep,
    service: PurchaseServiceDep,
) -> PurchaseOrderResponseDto:
    return service.create_purchase_order(payload, actor_id=current_user.id)


@router.get(
    "/purchase-orders/{order_id}",
    response_model=PurchaseOrderResponseDto,
    summary="Consultar el detalle de un pedido de compra",
)
def get_purchase_order(
    order_id: UUID,
    _current_user: CurrentUserDep,
    service: PurchaseServiceDep,
) -> PurchaseOrderResponseDto:
    return service.get_purchase_order(order_id)


@router.post(
    "/purchase-orders/{order_id}/deliver",
    response_model=PurchaseOrderResponseDto,
    summary="Marcar pedido de compra como ENTREGADO (suma mercadería al Stock + Kardex)",
)
def deliver_purchase_order(
    order_id: UUID,
    current_user: CurrentUserDep,
    service: PurchaseServiceDep,
) -> PurchaseOrderResponseDto:
    return service.mark_order_delivered(order_id, actor_id=current_user.id)


@router.post(
    "/purchase-orders/{order_id}/cancel",
    response_model=PurchaseOrderResponseDto,
    summary="Cancelar un pedido de compra aún no entregado y sin pagos",
)
def cancel_purchase_order(
    order_id: UUID,
    _current_user: CurrentUserDep,
    service: PurchaseServiceDep,
) -> PurchaseOrderResponseDto:
    return service.cancel_order(order_id)


@router.post(
    "/purchase-orders/{order_id}/payments",
    response_model=PurchaseOrderResponseDto,
    summary="Registrar un pago parcial o total descontando de la cuenta de Caja elegida",
)
def pay_purchase_order(
    order_id: UUID,
    payload: RegisterPurchasePaymentDto,
    current_user: CurrentUserDep,
    service: PurchaseServiceDep,
) -> PurchaseOrderResponseDto:
    return service.register_order_payment(order_id, payload, actor_id=current_user.id)
