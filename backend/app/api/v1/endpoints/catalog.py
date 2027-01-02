"""Endpoints REST protegidos para Categorías, Productos, Kardex e Importación Odoo (#19)."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CatalogServiceDep, CurrentUserDep
from app.application.dtos.catalog_dto import (
    AdjustStockRequestDto,
    BatchDeleteProductsDto,
    BatchDeleteProductsResultDto,
    CategoryResponseDto,
    CreateCategoryDto,
    CreateProductDto,
    ImportProductsFileDto,
    ImportProductsResultDto,
    MassPriceUpdateRequestDto,
    MassPriceUpdateResponseDto,
    ProductResponseDto,
    StockMovementResponseDto,
    UpdateCategoryDto,
    UpdateProductDto,
)

router = APIRouter(tags=["Catalog & Stock"])


@router.get(
    "/categories",
    response_model=list[CategoryResponseDto],
    summary="Listar todas las categorías de productos",
)
def list_categories(
    _current_user: CurrentUserDep,
    service: CatalogServiceDep,
) -> list[CategoryResponseDto]:
    return service.list_categories()


@router.post(
    "/categories",
    response_model=CategoryResponseDto,
    status_code=status.HTTP_201_CREATED,
    summary="Crear una nueva categoría o subcategoría de productos",
)
def create_category(
    payload: CreateCategoryDto,
    _current_user: CurrentUserDep,
    service: CatalogServiceDep,
) -> CategoryResponseDto:
    return service.create_category(payload)


@router.put(
    "/categories/{category_id}",
    response_model=CategoryResponseDto,
    summary="Actualizar nombre o categoría padre de una categoría/subcategoría (#62)",
)
def update_category(
    category_id: UUID,
    payload: UpdateCategoryDto,
    _current_user: CurrentUserDep,
    service: CatalogServiceDep,
) -> CategoryResponseDto:
    return service.update_category(category_id, payload)


@router.delete(
    "/categories/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar una categoría de productos (los productos quedan Sin categoría)",
)
def delete_category(
    category_id: UUID,
    _current_user: CurrentUserDep,
    service: CatalogServiceDep,
) -> Response:
    service.delete_category(category_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/products",
    response_model=list[ProductResponseDto],
    summary="Listar productos con filtro opcional por categoría o texto/código",
)
def list_products(
    _current_user: CurrentUserDep,
    service: CatalogServiceDep,
    category_id: Annotated[UUID | None, Query()] = None,
    search: Annotated[str | None, Query()] = None,
) -> list[ProductResponseDto]:
    return service.list_products(category_id=category_id, search=search)


@router.post(
    "/products",
    response_model=ProductResponseDto,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar un nuevo producto (genera movimiento Kardex si tiene stock inicial)",
)
def create_product(
    payload: CreateProductDto,
    current_user: CurrentUserDep,
    service: CatalogServiceDep,
) -> ProductResponseDto:
    return service.create_product(payload, actor_id=current_user.id)


@router.get(
    "/products/export",
    summary="Exportar productos eligiendo formato y columnas dinámicas (#62)",
)
def export_products(
    _current_user: CurrentUserDep,
    service: CatalogServiceDep,
    format: Annotated[Literal["xlsx", "csv"], Query()] = "xlsx",
    category_id: Annotated[UUID | None, Query()] = None,
    search: Annotated[str | None, Query()] = None,
    fields: Annotated[str | None, Query()] = None,
) -> Response:
    selected_fields = (
        [f.strip() for f in fields.split(",") if f.strip()] if fields else None
    )
    content, media_type, filename = service.export_products(
        export_format=format,
        category_id=category_id,
        search=search,
        fields=selected_fields,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/products/import",
    response_model=ImportProductsResultDto,
    summary="Importar productos desde archivo Excel (.xlsx) o CSV (.csv) de Odoo",
)
def import_products(
    payload: ImportProductsFileDto,
    current_user: CurrentUserDep,
    service: CatalogServiceDep,
) -> ImportProductsResultDto:
    return service.import_products(payload, actor_id=current_user.id)


@router.post(
    "/products/batch/delete",
    response_model=BatchDeleteProductsResultDto,
    summary="Eliminar físicamente por lote los productos seleccionados",
)
def batch_delete_products(
    payload: BatchDeleteProductsDto,
    _current_user: CurrentUserDep,
    service: CatalogServiceDep,
) -> BatchDeleteProductsResultDto:
    return service.batch_delete_products(payload)


@router.post(
    "/products/mass-price-update",
    response_model=MassPriceUpdateResponseDto,
    summary="Previsualizar o aplicar actualización masiva porcentual de precios/costos (#60)",
)
def mass_update_prices(
    payload: MassPriceUpdateRequestDto,
    _current_user: CurrentUserDep,
    service: CatalogServiceDep,
) -> MassPriceUpdateResponseDto:
    return service.mass_update_prices(payload)


@router.get(
    "/products/{product_id}",
    response_model=ProductResponseDto,
    summary="Obtener detalle de un producto",
)
def get_product(
    product_id: UUID,
    _current_user: CurrentUserDep,
    service: CatalogServiceDep,
) -> ProductResponseDto:
    return service.get_product(product_id)


@router.put(
    "/products/{product_id}",
    response_model=ProductResponseDto,
    summary="Actualizar datos y precios de un producto",
)
def update_product(
    product_id: UUID,
    payload: UpdateProductDto,
    _current_user: CurrentUserDep,
    service: CatalogServiceDep,
) -> ProductResponseDto:
    return service.update_product(product_id, payload)


@router.delete(
    "/products/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar físicamente un producto que no figure en pedidos activos/entregados",
)
def delete_product(
    product_id: UUID,
    _current_user: CurrentUserDep,
    service: CatalogServiceDep,
) -> Response:
    service.delete_product(product_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/products/{product_id}/stock-adjustments",
    response_model=ProductResponseDto,
    summary="Registrar un ajuste auditable de stock (+ ingreso / - salida)",
)
def adjust_stock(
    product_id: UUID,
    payload: AdjustStockRequestDto,
    current_user: CurrentUserDep,
    service: CatalogServiceDep,
) -> ProductResponseDto:
    return service.adjust_stock(product_id, payload, actor_id=current_user.id)


@router.get(
    "/products/{product_id}/stock-movements",
    response_model=list[StockMovementResponseDto],
    summary="Consultar el historial auditable de stock (Kardex) de un producto",
)
def list_stock_movements(
    product_id: UUID,
    _current_user: CurrentUserDep,
    service: CatalogServiceDep,
) -> list[StockMovementResponseDto]:
    return service.list_stock_movements(product_id)
