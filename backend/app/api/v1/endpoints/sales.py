"""Endpoints REST protegidos para Clientes (Kioscos), Pedidos de Venta y Cuenta Corriente."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUserDep, SalesServiceDep
from app.application.dtos.sales_dto import (
    CreateCustomerDto,
    CreateSaleOrderDto,
    CustomerResponseDto,
    RegisterSalePaymentDto,
    SaleOrderResponseDto,
    UpdateCustomerDto,
)
from app.domain.enums import OrderDeliveryStatus

router = APIRouter(tags=["Customers & Sales"])


@router.get(
    "/customers",
    response_model=list[CustomerResponseDto],
    summary="Listar clientes (kioscos) junto con su saldo deudor en Cuenta Corriente",
)
def list_customers(
    _current_user: CurrentUserDep,
    service: SalesServiceDep,
) -> list[CustomerResponseDto]:
    return service.list_customers()


@router.post(
    "/customers",
    response_model=CustomerResponseDto,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar un nuevo cliente (solo nombre obligatorio; dirección, tel y email opc.)",
)
def create_customer(
    payload: CreateCustomerDto,
    _current_user: CurrentUserDep,
    service: SalesServiceDep,
) -> CustomerResponseDto:
    return service.create_customer(payload)


@router.put(
    "/customers/{customer_id}",
    response_model=CustomerResponseDto,
    summary="Actualizar los datos de un cliente existente",
)
def update_customer(
    customer_id: UUID,
    payload: UpdateCustomerDto,
    _current_user: CurrentUserDep,
    service: SalesServiceDep,
) -> CustomerResponseDto:
    return service.update_customer(customer_id, payload)


@router.get(
    "/sale-orders",
    response_model=list[SaleOrderResponseDto],
    summary="Listar pedidos de venta con filtro opcional por cliente o estado de entrega",
)
def list_sale_orders(
    _current_user: CurrentUserDep,
    service: SalesServiceDep,
    customer_id: Annotated[UUID | None, Query()] = None,
    delivery_status: Annotated[OrderDeliveryStatus | None, Query()] = None,
) -> list[SaleOrderResponseDto]:
    return service.list_sale_orders(
        customer_id=customer_id,
        delivery_status=delivery_status,
    )


@router.post(
    "/sale-orders",
    response_model=SaleOrderResponseDto,
    status_code=status.HTTP_201_CREATED,
    summary="Levantar un nuevo pedido de venta con descuentos opcionales y snapshot de costo",
)
def create_sale_order(
    payload: CreateSaleOrderDto,
    current_user: CurrentUserDep,
    service: SalesServiceDep,
) -> SaleOrderResponseDto:
    return service.create_sale_order(payload, actor_id=current_user.id)


@router.get(
    "/sale-orders/{order_id}",
    response_model=SaleOrderResponseDto,
    summary="Consultar el detalle completo de un pedido/factura de venta",
)
def get_sale_order(
    order_id: UUID,
    _current_user: CurrentUserDep,
    service: SalesServiceDep,
) -> SaleOrderResponseDto:
    return service.get_sale_order(order_id)


@router.post(
    "/sale-orders/{order_id}/deliver",
    response_model=SaleOrderResponseDto,
    summary="Marcar pedido como ENTREGADO (valida y descuenta Stock + registra Kardex)",
)
def deliver_sale_order(
    order_id: UUID,
    current_user: CurrentUserDep,
    service: SalesServiceDep,
) -> SaleOrderResponseDto:
    return service.mark_order_delivered(order_id, actor_id=current_user.id)


@router.post(
    "/sale-orders/{order_id}/cancel",
    response_model=SaleOrderResponseDto,
    summary="Cancelar un pedido de venta aún no entregado y sin cobros",
)
def cancel_sale_order(
    order_id: UUID,
    _current_user: CurrentUserDep,
    service: SalesServiceDep,
) -> SaleOrderResponseDto:
    return service.cancel_order(order_id)


@router.post(
    "/sale-orders/{order_id}/payments",
    response_model=SaleOrderResponseDto,
    summary="Registrar un cobro parcial o total ingresando dinero en la cuenta de Caja elegida",
)
def pay_sale_order(
    order_id: UUID,
    payload: RegisterSalePaymentDto,
    current_user: CurrentUserDep,
    service: SalesServiceDep,
) -> SaleOrderResponseDto:
    return service.register_order_payment(order_id, payload, actor_id=current_user.id)
