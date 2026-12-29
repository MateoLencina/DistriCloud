"""Endpoints REST protegidos para Clientes (Kioscos), Pedidos de Venta y Acciones Masivas (#15)."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUserDep, SalesServiceDep
from app.application.dtos.sales_dto import (
    BatchDeleteOrdersResultDto,
    BatchSaleOperationResultDto,
    BatchSaleOrderIdsDto,
    BatchSalePaymentDto,
    CreateCustomerDto,
    CreateSaleOrderDto,
    CustomerResponseDto,
    ImportPartiesFileDto,
    ImportPartiesResultDto,
    RegisterSalePaymentDto,
    SaleOrderResponseDto,
    UpdateCustomerDto,
    UpdateSaleOrderDto,
)
from app.domain.enums import OrderDeliveryStatus, PaymentStatus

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
    summary="Registrar un nuevo cliente (solo nombre obligatorio; ciudad, dirección, tel opc.)",
)
def create_customer(
    payload: CreateCustomerDto,
    _current_user: CurrentUserDep,
    service: SalesServiceDep,
) -> CustomerResponseDto:
    return service.create_customer(payload)


@router.get(
    "/customers/export",
    summary="Exportar el listado de clientes a Excel (.xlsx) o CSV (.csv) (#46)",
)
def export_customers(
    _current_user: CurrentUserDep,
    service: SalesServiceDep,
    format: Annotated[Literal["xlsx", "csv"], Query()] = "xlsx",
) -> Response:
    content, media_type, filename = service.export_customers(export_format=format)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/customers/import",
    response_model=ImportPartiesResultDto,
    summary="Importar clientes desde archivo Excel (.xlsx) o CSV (.csv) (#46)",
)
def import_customers(
    payload: ImportPartiesFileDto,
    _current_user: CurrentUserDep,
    service: SalesServiceDep,
) -> ImportPartiesResultDto:
    return service.import_customers(payload)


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


@router.delete(
    "/customers/{customer_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar un cliente sin pedidos de venta activos",
)
def delete_customer(
    customer_id: UUID,
    _current_user: CurrentUserDep,
    service: SalesServiceDep,
) -> Response:
    service.delete_customer(customer_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/sale-orders",
    response_model=list[SaleOrderResponseDto],
    summary="Listar pedidos de venta con filtros avanzados estilo Odoo",
)
def list_sale_orders(
    _current_user: CurrentUserDep,
    service: SalesServiceDep,
    customer_id: Annotated[UUID | None, Query()] = None,
    delivery_status: Annotated[OrderDeliveryStatus | None, Query()] = None,
    exclude_cancelled: Annotated[bool, Query()] = True,
    payment_status: Annotated[PaymentStatus | None, Query()] = None,
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=120)] = None,
) -> list[SaleOrderResponseDto]:
    return service.list_sale_orders(
        customer_id=customer_id,
        delivery_status=delivery_status,
        exclude_cancelled=exclude_cancelled,
        payment_status=payment_status,
        start_date=start_date,
        end_date=end_date,
        search=search,
    )


@router.post(
    "/sale-orders",
    response_model=SaleOrderResponseDto,
    status_code=status.HTTP_201_CREATED,
    summary="Levantar un nuevo pedido de venta con numeración S00001 correlativa",
)
def create_sale_order(
    payload: CreateSaleOrderDto,
    current_user: CurrentUserDep,
    service: SalesServiceDep,
) -> SaleOrderResponseDto:
    return service.create_sale_order(payload, actor_id=current_user.id)


@router.post(
    "/sale-orders/batch/confirm",
    response_model=BatchSaleOperationResultDto,
    summary="Confirmar en lote los pedidos de venta seleccionados (DRAFT -> CONFIRMED)",
)
def batch_confirm_sale_orders(
    payload: BatchSaleOrderIdsDto,
    _current_user: CurrentUserDep,
    service: SalesServiceDep,
) -> BatchSaleOperationResultDto:
    return service.batch_confirm_orders(payload)


@router.post(
    "/sale-orders/batch/deliver",
    response_model=BatchSaleOperationResultDto,
    summary="Marcar como ENTREGADOS los pedidos seleccionados (-Stock + Kardex)",
)
def batch_deliver_sale_orders(
    payload: BatchSaleOrderIdsDto,
    current_user: CurrentUserDep,
    service: SalesServiceDep,
) -> BatchSaleOperationResultDto:
    return service.batch_deliver_orders(payload, actor_id=current_user.id)


@router.post(
    "/sale-orders/batch/payments",
    response_model=BatchSaleOperationResultDto,
    summary="Cobrar el saldo pendiente completo de los pedidos seleccionados hacia Caja",
)
def batch_pay_sale_orders(
    payload: BatchSalePaymentDto,
    current_user: CurrentUserDep,
    service: SalesServiceDep,
) -> BatchSaleOperationResultDto:
    return service.batch_pay_orders(payload, actor_id=current_user.id)


@router.post(
    "/sale-orders/batch/delete",
    response_model=BatchDeleteOrdersResultDto,
    summary="Eliminar físicamente en lote pedidos de venta sin devolver el stock",
)
def batch_delete_sale_orders(
    payload: BatchSaleOrderIdsDto,
    _current_user: CurrentUserDep,
    service: SalesServiceDep,
) -> BatchDeleteOrdersResultDto:
    return service.batch_delete_orders(payload)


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


@router.put(
    "/sale-orders/{order_id}",
    response_model=SaleOrderResponseDto,
    summary="Editar un pedido de venta en estado Por confirmar o Confirmado (previo a entrega)",
)
def update_sale_order(
    order_id: UUID,
    payload: UpdateSaleOrderDto,
    _current_user: CurrentUserDep,
    service: SalesServiceDep,
) -> SaleOrderResponseDto:
    return service.update_sale_order(order_id, payload)


@router.delete(
    "/sale-orders/{order_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar físicamente un pedido de venta (sin devolver stock)",
)
def delete_sale_order(
    order_id: UUID,
    _current_user: CurrentUserDep,
    service: SalesServiceDep,
) -> Response:
    service.delete_order(order_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/sale-orders/{order_id}/confirm",
    response_model=SaleOrderResponseDto,
    summary="Confirmar un pedido de venta individual (DRAFT -> CONFIRMED)",
)
def confirm_sale_order(
    order_id: UUID,
    _current_user: CurrentUserDep,
    service: SalesServiceDep,
) -> SaleOrderResponseDto:
    return service.confirm_order(order_id)


@router.post(
    "/sale-orders/{order_id}/deliver",
    response_model=SaleOrderResponseDto,
    summary="Marcar pedido como ENTREGADO (descuenta Stock + registra Kardex)",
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


@router.post(
    "/sale-orders/{order_id}/authorize-arca",
    response_model=SaleOrderResponseDto,
    summary="Solicitar autorización electrónica CAE ante ARCA (WSFEv1 / Simulación) y QR oficial",
)
def authorize_sale_order_in_arca(
    order_id: UUID,
    _current_user: CurrentUserDep,
    service: SalesServiceDep,
) -> SaleOrderResponseDto:
    return service.authorize_order_in_arca(order_id)
