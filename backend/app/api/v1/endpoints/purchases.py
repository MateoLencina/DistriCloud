"""Endpoints REST protegidos para Proveedores y Pedidos de Compra (HU-02, HU-03, #15)."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUserDep, PurchaseServiceDep
from app.application.dtos.purchase_dto import (
    BatchDeletePurchaseOrdersResultDto,
    BatchPurchaseOperationResultDto,
    BatchPurchaseOrderIdsDto,
    BatchPurchasePaymentDto,
    CreatePurchaseOrderDto,
    CreateSupplierDto,
    PurchaseOrderResponseDto,
    RegisterPurchasePaymentDto,
    RenameSupplierDto,
    SupplierResponseDto,
    UpdatePurchaseOrderDto,
)
from app.application.dtos.sales_dto import (
    ImportPartiesFileDto,
    ImportPartiesResultDto,
)
from app.domain.enums import OrderDeliveryStatus, PaymentStatus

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


@router.get(
    "/suppliers/export",
    summary="Exportar el listado de proveedores a Excel (.xlsx) o CSV (.csv) (#46)",
)
def export_suppliers(
    _current_user: CurrentUserDep,
    service: PurchaseServiceDep,
    format: Annotated[Literal["xlsx", "csv"], Query()] = "xlsx",
) -> Response:
    content, media_type, filename = service.export_suppliers(export_format=format)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/suppliers/import",
    response_model=ImportPartiesResultDto,
    summary="Importar proveedores desde archivo Excel (.xlsx) o CSV (.csv) (#46)",
)
def import_suppliers(
    payload: ImportPartiesFileDto,
    _current_user: CurrentUserDep,
    service: PurchaseServiceDep,
) -> ImportPartiesResultDto:
    return service.import_suppliers(payload)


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


@router.delete(
    "/suppliers/{supplier_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar un proveedor sin pedidos de compra activos",
)
def delete_supplier(
    supplier_id: UUID,
    _current_user: CurrentUserDep,
    service: PurchaseServiceDep,
) -> Response:
    service.delete_supplier(supplier_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/purchase-orders",
    response_model=list[PurchaseOrderResponseDto],
    summary="Listar pedidos de compra con filtros avanzados estilo Odoo",
)
def list_purchase_orders(
    _current_user: CurrentUserDep,
    service: PurchaseServiceDep,
    supplier_id: Annotated[UUID | None, Query()] = None,
    delivery_status: Annotated[OrderDeliveryStatus | None, Query()] = None,
    exclude_cancelled: Annotated[bool, Query()] = True,
    payment_status: Annotated[PaymentStatus | None, Query()] = None,
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=120)] = None,
) -> list[PurchaseOrderResponseDto]:
    return service.list_purchase_orders(
        supplier_id=supplier_id,
        delivery_status=delivery_status,
        exclude_cancelled=exclude_cancelled,
        payment_status=payment_status,
        start_date=start_date,
        end_date=end_date,
        search=search,
    )


@router.post(
    "/purchase-orders",
    response_model=PurchaseOrderResponseDto,
    status_code=status.HTTP_201_CREATED,
    summary="Crear un nuevo pedido de compra con numeración P00001 correlativa",
)
def create_purchase_order(
    payload: CreatePurchaseOrderDto,
    current_user: CurrentUserDep,
    service: PurchaseServiceDep,
) -> PurchaseOrderResponseDto:
    return service.create_purchase_order(payload, actor_id=current_user.id)


@router.post(
    "/purchase-orders/batch/confirm",
    response_model=BatchPurchaseOperationResultDto,
    summary="Confirmar en lote los pedidos de compra seleccionados (DRAFT -> CONFIRMED)",
)
def batch_confirm_purchase_orders(
    payload: BatchPurchaseOrderIdsDto,
    _current_user: CurrentUserDep,
    service: PurchaseServiceDep,
) -> BatchPurchaseOperationResultDto:
    return service.batch_confirm_orders(payload)


@router.post(
    "/purchase-orders/batch/deliver",
    response_model=BatchPurchaseOperationResultDto,
    summary="Marcar como ENTREGADOS los pedidos seleccionados (+Stock + Kardex)",
)
def batch_deliver_purchase_orders(
    payload: BatchPurchaseOrderIdsDto,
    current_user: CurrentUserDep,
    service: PurchaseServiceDep,
) -> BatchPurchaseOperationResultDto:
    return service.batch_deliver_orders(payload, actor_id=current_user.id)


@router.post(
    "/purchase-orders/batch/payments",
    response_model=BatchPurchaseOperationResultDto,
    summary="Pagar el saldo pendiente completo de los pedidos seleccionados desde Caja",
)
def batch_pay_purchase_orders(
    payload: BatchPurchasePaymentDto,
    current_user: CurrentUserDep,
    service: PurchaseServiceDep,
) -> BatchPurchaseOperationResultDto:
    return service.batch_pay_orders(payload, actor_id=current_user.id)


@router.post(
    "/purchase-orders/batch/delete",
    response_model=BatchDeletePurchaseOrdersResultDto,
    summary="Eliminar físicamente en lote pedidos de compra sin revertir el stock",
)
def batch_delete_purchase_orders(
    payload: BatchPurchaseOrderIdsDto,
    _current_user: CurrentUserDep,
    service: PurchaseServiceDep,
) -> BatchDeletePurchaseOrdersResultDto:
    return service.batch_delete_orders(payload)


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


@router.put(
    "/purchase-orders/{order_id}",
    response_model=PurchaseOrderResponseDto,
    summary="Editar un pedido de compra en estado Por confirmar o Confirmado (previo a entrega)",
)
def update_purchase_order(
    order_id: UUID,
    payload: UpdatePurchaseOrderDto,
    _current_user: CurrentUserDep,
    service: PurchaseServiceDep,
) -> PurchaseOrderResponseDto:
    return service.update_purchase_order(order_id, payload)


@router.delete(
    "/purchase-orders/{order_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar físicamente un pedido de compra (sin revertir stock)",
)
def delete_purchase_order(
    order_id: UUID,
    _current_user: CurrentUserDep,
    service: PurchaseServiceDep,
) -> Response:
    service.delete_order(order_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/purchase-orders/{order_id}/confirm",
    response_model=PurchaseOrderResponseDto,
    summary="Confirmar un pedido de compra individual (DRAFT -> CONFIRMED)",
)
def confirm_purchase_order(
    order_id: UUID,
    _current_user: CurrentUserDep,
    service: PurchaseServiceDep,
) -> PurchaseOrderResponseDto:
    return service.confirm_order(order_id)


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
