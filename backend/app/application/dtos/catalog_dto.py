"""DTOs de entrada y salida para Categorías, Productos y Movimientos de Stock."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.entities.catalog import Category, Product, StockMovement
from app.domain.enums import MassPriceUpdateTarget, StockMovementType


class CreateCategoryDto(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    parent_id: UUID | None = None


class UpdateCategoryDto(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    parent_id: UUID | None = None


class CategoryResponseDto(BaseModel):
    id: UUID
    name: str
    parent_id: UUID | None = None
    parent_name: str | None = None
    full_name: str
    created_at: datetime

    @classmethod
    def from_entity(
        cls,
        category: Category,
        *,
        parent_name: str | None = None,
        full_name: str | None = None,
    ) -> "CategoryResponseDto":
        computed_full = (
            full_name
            if full_name
            else (f"{parent_name} / {category.name}" if parent_name else category.name)
        )
        return cls(
            id=category.id,
            name=category.name,
            parent_id=category.parent_id,
            parent_name=parent_name,
            full_name=computed_full,
            created_at=category.created_at,
        )


class CreateProductDto(BaseModel):
    """Permite dar de alta un producto enviando únicamente su nombre (RF-03)."""

    name: str = Field(min_length=2, max_length=140)
    code: str | None = Field(default=None, max_length=40)
    category_id: UUID | None = None
    initial_stock: int = Field(default=0, ge=0)
    cost_price_1: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    cost_price_2: Decimal | None = Field(default=None, ge=Decimal("0"))
    margin_percent: Decimal = Field(
        default=Decimal("0"), ge=Decimal("0"), lt=Decimal("100")
    )
    sale_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    vat_rate: Decimal = Field(default=Decimal("21.00"), ge=Decimal("0"))


class UpdateProductDto(BaseModel):
    name: str = Field(min_length=2, max_length=140)
    code: str | None = Field(default=None, max_length=40)
    category_id: UUID | None = None
    cost_price_1: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    cost_price_2: Decimal | None = Field(default=None, ge=Decimal("0"))
    margin_percent: Decimal = Field(
        default=Decimal("0"), ge=Decimal("0"), lt=Decimal("100")
    )
    sale_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    vat_rate: Decimal = Field(default=Decimal("21.00"), ge=Decimal("0"))
    is_active: bool = True


class ProductResponseDto(BaseModel):
    id: UUID
    code: str
    name: str
    category_id: UUID | None
    category_name: str
    current_stock: int
    cost_price_1: Decimal
    cost_price_2: Decimal | None
    margin_percent: Decimal
    suggested_sale_price: Decimal
    sale_price: Decimal
    vat_rate: Decimal
    is_active: bool
    created_at: datetime

    @classmethod
    def from_entity(cls, product: Product, category_name: str) -> "ProductResponseDto":
        assert product.sale_price is not None
        effective_margin = (
            product.sale_margin_percent
            if product.sale_price > Decimal("0.00")
            else product.margin_percent
        )
        return cls(
            id=product.id,
            code=product.code,
            name=product.name,
            category_id=product.category_id,
            category_name=category_name,
            current_stock=product.current_stock,
            cost_price_1=product.cost_price_1,
            cost_price_2=product.cost_price_2,
            margin_percent=effective_margin,
            suggested_sale_price=product.suggested_sale_price,
            sale_price=product.sale_price,
            vat_rate=product.vat_rate,
            is_active=product.is_active,
            created_at=product.created_at,
        )


class AdjustStockRequestDto(BaseModel):
    quantity_delta: int
    notes: str | None = Field(default=None, max_length=255)


class StockMovementResponseDto(BaseModel):
    id: UUID
    product_id: UUID
    movement_type: StockMovementType
    quantity_delta: int
    resulting_stock: int
    created_by_id: UUID
    notes: str | None
    occurred_at: datetime

    @classmethod
    def from_entity(cls, movement: StockMovement) -> "StockMovementResponseDto":
        return cls(
            id=movement.id,
            product_id=movement.product_id,
            movement_type=movement.movement_type,
            quantity_delta=movement.quantity_delta,
            resulting_stock=movement.resulting_stock,
            created_by_id=movement.created_by_id,
            notes=movement.notes,
            occurred_at=movement.occurred_at,
        )


class BatchDeleteProductsDto(BaseModel):
    product_ids: list[UUID] = Field(min_length=1)


class BatchDeleteProductsResultDto(BaseModel):
    deleted_count: int
    skipped_in_use: list[str]


class ImportProductsFileDto(BaseModel):
    filename: str = Field(min_length=3, max_length=255)
    content_base64: str = Field(min_length=1)
    update_existing: bool = True


class ImportProductsResultDto(BaseModel):
    created_count: int
    updated_count: int
    categories_created_count: int
    warnings: list[str]


class MassPriceUpdateRequestDto(BaseModel):
    target: MassPriceUpdateTarget = MassPriceUpdateTarget.SALE_PRICE
    percentage: Decimal = Field(ge=Decimal("-95.00"), le=Decimal("1000.00"))
    category_id: UUID | None = None
    product_ids: list[UUID] | None = None
    round_commercial: bool = True
    dry_run: bool = False


class MassPriceUpdatePreviewItemDto(BaseModel):
    product_id: UUID
    product_code: str
    product_name: str
    category_name: str
    previous_cost_1: Decimal
    new_cost_1: Decimal
    previous_cost_2: Decimal | None
    new_cost_2: Decimal | None
    previous_sale_price: Decimal
    new_sale_price: Decimal


class MassPriceUpdateResponseDto(BaseModel):
    dry_run: bool
    target: MassPriceUpdateTarget
    percentage: Decimal
    round_commercial: bool
    matched_count: int
    updated_count: int
    items: list[MassPriceUpdatePreviewItemDto]
