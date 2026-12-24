"""Pruebas unitarias de entidades de Catálogo y caso de uso CatalogService (HU-01)."""

from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.application.dtos.catalog_dto import (
    AdjustStockRequestDto,
    CreateCategoryDto,
    CreateProductDto,
    UpdateProductDto,
)
from app.application.services.catalog_service import CatalogService
from app.domain.entities.catalog import Category, Product, StockMovement
from app.domain.exceptions import (
    BusinessRuleViolationError,
    DuplicateEntityError,
    NotFoundError,
)


class InMemoryCategoryRepository:
    def __init__(self) -> None:
        self._items: dict[UUID, Category] = {}

    def get_by_id(self, category_id: UUID) -> Category | None:
        return self._items.get(category_id)

    def get_by_name(self, name: str) -> Category | None:
        target = name.strip().lower()
        return next((c for c in self._items.values() if c.name.lower() == target), None)

    def list_all(self) -> list[Category]:
        return list(self._items.values())

    def save(self, category: Category) -> Category:
        self._items[category.id] = category
        return category


class InMemoryProductRepository:
    def __init__(self) -> None:
        self._items: dict[UUID, Product] = {}

    def get_by_id(self, product_id: UUID) -> Product | None:
        return self._items.get(product_id)

    def get_by_code(self, code: str) -> Product | None:
        target = code.strip().upper()
        return next((p for p in self._items.values() if p.code == target), None)

    def next_sequential_code(self) -> str:
        existing = {p.code for p in self._items.values()}
        nums = [int(c) for c in existing if c.isdigit()]
        candidate = (max(nums) + 1) if nums else 1
        while str(candidate) in existing:
            candidate += 1
        return str(candidate)

    def list_all(
        self,
        category_id: UUID | None = None,
        search: str | None = None,
    ) -> list[Product]:
        results = list(self._items.values())
        if category_id is not None:
            results = [p for p in results if p.category_id == category_id]
        if search:
            term = search.strip().lower()
            results = [
                p for p in results if term in p.name.lower() or term in p.code.lower()
            ]
        return results

    def save(self, product: Product, commit: bool = True) -> Product:
        _ = commit
        self._items[product.id] = product
        return product


class InMemoryStockMovementRepository:
    def __init__(self) -> None:
        self._items: list[StockMovement] = []

    def list_by_product(self, product_id: UUID) -> list[StockMovement]:
        return [m for m in self._items if m.product_id == product_id]

    def save(self, movement: StockMovement, commit: bool = True) -> StockMovement:
        _ = commit
        self._items.append(movement)
        return movement


def build_catalog_service() -> CatalogService:
    return CatalogService(
        category_repo=InMemoryCategoryRepository(),
        product_repo=InMemoryProductRepository(),
        stock_movement_repo=InMemoryStockMovementRepository(),
    )


def test_product_auto_calculates_sale_price_and_allows_manual_rounding() -> None:
    cat_id = uuid4()
    # 1. Sin sale_price explicito: calcula Costo 1 * (1 + Margen / 100)
    auto_product = Product(
        code=" 101 ",
        name=" Alfajor Triple ",
        category_id=cat_id,
        cost_price_1=Decimal("835.00"),
        cost_price_2=Decimal("860.00"),
        margin_percent=Decimal("30.00"),
    )
    assert auto_product.code == "101"
    assert auto_product.suggested_sale_price == Decimal("1085.50")
    assert auto_product.sale_price == Decimal("1085.50")

    # 2. Con redondeo manual del socio (ej. $1100.00): conserva ambos
    rounded_product = Product(
        code="102",
        name="Gaseosa 500ml",
        category_id=cat_id,
        cost_price_1=Decimal("835.00"),
        margin_percent=Decimal("30.00"),
        sale_price=Decimal("1100.00"),
    )
    assert rounded_product.suggested_sale_price == Decimal("1085.50")
    assert rounded_product.sale_price == Decimal("1100.00")


def test_product_and_category_domain_validations() -> None:
    with pytest.raises(BusinessRuleViolationError):
        Category(name="A")

    cat_id = uuid4()
    with pytest.raises(BusinessRuleViolationError):
        Product(code="", name="Coca", category_id=cat_id, cost_price_1=Decimal("10"))

    with pytest.raises(BusinessRuleViolationError):
        Product(code="1", name="X", category_id=cat_id, cost_price_1=Decimal("10"))

    with pytest.raises(BusinessRuleViolationError):
        Product(code="1", name="Coca", category_id=cat_id, cost_price_1=Decimal("-1"))

    with pytest.raises(BusinessRuleViolationError):
        Product(
            code="1",
            name="Coca",
            category_id=cat_id,
            cost_price_1=Decimal("10"),
            cost_price_2=Decimal("-5"),
        )


def test_catalog_service_creates_product_records_kardex_and_prevents_negative_stock() -> None:
    service = build_catalog_service()
    actor_id = uuid4()

    cat = service.create_category(CreateCategoryDto(name="Golosinas"))
    assert len(service.list_categories()) == 1

    with pytest.raises(DuplicateEntityError):
        service.create_category(CreateCategoryDto(name="golosinas"))

    prod = service.create_product(
        CreateProductDto(
            code="alf-01",
            name="Alfajor Chocolate",
            category_id=cat.id,
            initial_stock=24,
            cost_price_1=Decimal("500"),
            cost_price_2=Decimal("520"),
            margin_percent=Decimal("35"),
            sale_price=Decimal("700"),
        ),
        actor_id=actor_id,
    )
    assert prod.code == "ALF-01"
    assert prod.current_stock == 24
    assert prod.suggested_sale_price == Decimal("675.00")
    assert prod.sale_price == Decimal("700.00")

    # El stock inicial debe haber dejado movimiento en Kardex (RN-03)
    movements = service.list_stock_movements(prod.id)
    assert len(movements) == 1
    assert movements[0].quantity_delta == 24
    assert movements[0].resulting_stock == 24

    # Ajuste negativo valido (-4 unidades por rotura)
    adjusted = service.adjust_stock(
        prod.id,
        AdjustStockRequestDto(quantity_delta=-4, notes="Envase roto"),
        actor_id=actor_id,
    )
    assert adjusted.current_stock == 20
    assert len(service.list_stock_movements(prod.id)) == 2

    # Ajuste que supera el stock en sistema: permitido, deja stock negativo (-5) para recuento
    negative_adj = service.adjust_stock(
        prod.id,
        AdjustStockRequestDto(quantity_delta=-25, notes="Diferencia a recontar"),
        actor_id=actor_id,
    )
    assert negative_adj.current_stock == -5


def test_catalog_service_update_and_error_paths() -> None:
    service = build_catalog_service()
    actor_id = uuid4()
    cat = service.create_category(CreateCategoryDto(name="Bebidas"))

    p1 = service.create_product(
        CreateProductDto(
            code="B01",
            name="Agua 500ml",
            category_id=cat.id,
            initial_stock=0,
            cost_price_1=Decimal("400"),
            margin_percent=Decimal("25"),
        ),
        actor_id=actor_id,
    )
    assert p1.sale_price == Decimal("500.00")
    assert len(service.list_stock_movements(p1.id)) == 0

    with pytest.raises(DuplicateEntityError):
        service.create_product(
            CreateProductDto(
                code="b01",
                name="Otra Agua",
                category_id=cat.id,
                cost_price_1=Decimal("400"),
            ),
            actor_id=actor_id,
        )

    updated = service.update_product(
        p1.id,
        UpdateProductDto(
            code="B01",
            name="Agua Mineral 500ml",
            category_id=cat.id,
            cost_price_1=Decimal("450"),
            cost_price_2=Decimal("430"),
            margin_percent=Decimal("30"),
            sale_price=Decimal("600"),
        ),
    )
    assert updated.cost_price_2 == Decimal("430.00")
    assert updated.sale_price == Decimal("600.00")
    assert len(service.list_products(category_id=cat.id, search="Mineral")) == 1

    with pytest.raises(NotFoundError):
        service.get_product(uuid4())


def test_create_product_with_only_name_auto_generates_code_and_defaults() -> None:
    service = build_catalog_service()
    actor_id = uuid4()

    first = service.create_product(CreateProductDto(name="Turrón Maní"), actor_id=actor_id)
    second = service.create_product(CreateProductDto(name="Chupetín Frutal"), actor_id=actor_id)

    assert first.code == "1"
    assert first.category_id is None
    assert first.category_name == "Sin categoría"
    assert first.current_stock == 0
    assert first.cost_price_1 == Decimal("0.00")
    assert first.sale_price == Decimal("0.00")
    assert second.code == "2"
