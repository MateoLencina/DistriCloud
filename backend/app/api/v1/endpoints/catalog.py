"""Endpoints REST protegidos para Categorías, Productos y Kardex de Stock (HU-01)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.deps import CatalogServiceDep, CurrentUserDep
from app.application.dtos.catalog_dto import (
    AdjustStockRequestDto,
    CategoryResponseDto,
    CreateCategoryDto,
    CreateProductDto,
    ProductResponseDto,
    StockMovementResponseDto,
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
    summary="Crear una nueva categoría de productos",
)
def create_category(
    payload: CreateCategoryDto,
    _current_user: CurrentUserDep,
    service: CatalogServiceDep,
) -> CategoryResponseDto:
    return service.create_category(payload)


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
