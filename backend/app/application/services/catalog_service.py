"""Casos de uso de Categorías, Catálogo de Productos y Kardex de Stock (HU-01)."""

from uuid import UUID

from app.application.dtos.catalog_dto import (
    AdjustStockRequestDto,
    CategoryResponseDto,
    CreateCategoryDto,
    CreateProductDto,
    ProductResponseDto,
    StockMovementResponseDto,
    UpdateProductDto,
)
from app.application.interfaces.catalog_repository import (
    CategoryRepository,
    ProductRepository,
    StockMovementRepository,
)
from app.domain.entities.catalog import Category, Product, StockMovement
from app.domain.enums import StockMovementType
from app.domain.exceptions import DuplicateEntityError, NotFoundError

UNCATEGORIZED_LABEL = "Sin categoría"


class CatalogService:
    """Orquesta la gestión de categorías, productos con doble costo y ajustes auditables."""

    def __init__(
        self,
        category_repo: CategoryRepository,
        product_repo: ProductRepository,
        stock_movement_repo: StockMovementRepository,
    ) -> None:
        self._category_repo = category_repo
        self._product_repo = product_repo
        self._stock_movement_repo = stock_movement_repo

    def create_category(self, dto: CreateCategoryDto) -> CategoryResponseDto:
        clean_name = dto.name.strip()
        if self._category_repo.get_by_name(clean_name) is not None:
            raise DuplicateEntityError(f"Ya existe una categoría llamada '{clean_name}'.")

        category = self._category_repo.save(Category(name=clean_name))
        return CategoryResponseDto.from_entity(category)

    def list_categories(self) -> list[CategoryResponseDto]:
        return [CategoryResponseDto.from_entity(c) for c in self._category_repo.list_all()]

    def create_product(
        self, dto: CreateProductDto, actor_id: UUID
    ) -> ProductResponseDto:
        category_id, category_name = self._resolve_optional_category(dto.category_id)
        normalized_code = self._resolve_product_code(dto.code)

        product = Product(
            code=normalized_code,
            name=dto.name,
            category_id=category_id,
            cost_price_1=dto.cost_price_1,
            cost_price_2=dto.cost_price_2,
            margin_percent=dto.margin_percent,
            sale_price=dto.sale_price,
            current_stock=0,
        )

        if dto.initial_stock > 0:
            resulting_stock = product.apply_stock_delta(dto.initial_stock)
            saved_product = self._product_repo.save(product, commit=False)
            movement = StockMovement(
                product_id=saved_product.id,
                movement_type=StockMovementType.MANUAL_ADJUSTMENT,
                quantity_delta=dto.initial_stock,
                resulting_stock=resulting_stock,
                created_by_id=actor_id,
                notes="Carga de stock inicial",
            )
            self._stock_movement_repo.save(movement, commit=True)
        else:
            saved_product = self._product_repo.save(product, commit=True)

        return ProductResponseDto.from_entity(saved_product, category_name=category_name)

    def update_product(
        self, product_id: UUID, dto: UpdateProductDto
    ) -> ProductResponseDto:
        existing = self._require_product(product_id)
        category_id, category_name = self._resolve_optional_category(dto.category_id)

        raw_code = (dto.code or "").strip().upper()
        normalized_code = raw_code if raw_code else existing.code
        by_code = self._product_repo.get_by_code(normalized_code)
        if by_code is not None and by_code.id != existing.id:
            raise DuplicateEntityError(
                f"Ya existe otro producto con el código '{normalized_code}'."
            )

        updated_entity = Product(
            id=existing.id,
            code=normalized_code,
            name=dto.name,
            category_id=category_id,
            cost_price_1=dto.cost_price_1,
            cost_price_2=dto.cost_price_2,
            margin_percent=dto.margin_percent,
            sale_price=dto.sale_price,
            current_stock=existing.current_stock,
            is_active=dto.is_active,
            created_at=existing.created_at,
        )
        saved = self._product_repo.save(updated_entity, commit=True)
        return ProductResponseDto.from_entity(saved, category_name=category_name)

    def get_product(self, product_id: UUID) -> ProductResponseDto:
        product = self._require_product(product_id)
        _, category_name = self._resolve_optional_category(product.category_id)
        return ProductResponseDto.from_entity(product, category_name=category_name)

    def list_products(
        self,
        category_id: UUID | None = None,
        search: str | None = None,
    ) -> list[ProductResponseDto]:
        categories_by_id = {c.id: c.name for c in self._category_repo.list_all()}
        products = self._product_repo.list_all(category_id=category_id, search=search)
        return [
            ProductResponseDto.from_entity(
                p,
                category_name=(
                    categories_by_id.get(p.category_id, UNCATEGORIZED_LABEL)
                    if p.category_id is not None
                    else UNCATEGORIZED_LABEL
                ),
            )
            for p in products
        ]

    def adjust_stock(
        self, product_id: UUID, dto: AdjustStockRequestDto, actor_id: UUID
    ) -> ProductResponseDto:
        product = self._require_product(product_id)
        _, category_name = self._resolve_optional_category(product.category_id)

        resulting_stock = product.apply_stock_delta(dto.quantity_delta)
        saved_product = self._product_repo.save(product, commit=False)
        movement = StockMovement(
            product_id=saved_product.id,
            movement_type=StockMovementType.MANUAL_ADJUSTMENT,
            quantity_delta=dto.quantity_delta,
            resulting_stock=resulting_stock,
            created_by_id=actor_id,
            notes=dto.notes,
        )
        self._stock_movement_repo.save(movement, commit=True)
        return ProductResponseDto.from_entity(saved_product, category_name=category_name)

    def list_stock_movements(self, product_id: UUID) -> list[StockMovementResponseDto]:
        self._require_product(product_id)
        movements = self._stock_movement_repo.list_by_product(product_id)
        return [StockMovementResponseDto.from_entity(m) for m in movements]

    def _resolve_product_code(self, raw_code: str | None) -> str:
        cleaned = (raw_code or "").strip().upper()
        if not cleaned:
            return self._product_repo.next_sequential_code()
        if self._product_repo.get_by_code(cleaned) is not None:
            raise DuplicateEntityError(
                f"Ya existe un producto registrado con el código '{cleaned}'."
            )
        return cleaned

    def _resolve_optional_category(
        self, category_id: UUID | None
    ) -> tuple[UUID | None, str]:
        if category_id is None:
            return None, UNCATEGORIZED_LABEL
        category = self._category_repo.get_by_id(category_id)
        if category is None:
            raise NotFoundError("La categoría seleccionada no existe.")
        return category.id, category.name

    def _require_product(self, product_id: UUID) -> Product:
        product = self._product_repo.get_by_id(product_id)
        if product is None:
            raise NotFoundError("El producto solicitado no existe.")
        return product
