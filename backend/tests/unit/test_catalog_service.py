"""Pruebas unitarias de Catálogo, Eliminación e Importación/Exportación Odoo (#19)."""

import base64
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.application.dtos.catalog_dto import (
    AdjustStockRequestDto,
    BatchDeleteProductsDto,
    CreateCategoryDto,
    CreateProductDto,
    ImportProductsFileDto,
    UpdateProductDto,
)
from app.application.services.catalog_service import CatalogService
from app.application.services.product_tabular_io import write_xlsx_bytes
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

    def delete(self, category_id: UUID) -> None:
        self._items.pop(category_id, None)


class InMemoryProductRepository:
    def __init__(self) -> None:
        self._items: dict[UUID, Product] = {}
        self.referenced_ids: set[UUID] = set()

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
        category_ids: list[UUID] | None = None,
    ) -> list[Product]:
        results = list(self._items.values())
        if category_ids is not None:
            id_set = set(category_ids)
            results = [p for p in results if p.category_id in id_set]
        elif category_id is not None:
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

    def has_active_order_references(self, product_id: UUID) -> bool:
        return product_id in self.referenced_ids

    def get_many_by_ids(self, product_ids: list[UUID]) -> list[Product]:
        return [self._items[pid] for pid in product_ids if pid in self._items]

    def find_ids_with_active_order_references(self, product_ids: list[UUID]) -> set[UUID]:
        return {pid for pid in product_ids if pid in self.referenced_ids}

    def delete_many(self, product_ids: list[UUID]) -> None:
        for pid in product_ids:
            self._items.pop(pid, None)

    def delete(self, product_id: UUID, commit: bool = True) -> None:
        _ = commit
        self._items.pop(product_id, None)

    def commit(self) -> None:
        return None


class InMemoryStockMovementRepository:
    def __init__(self) -> None:
        self._items: list[StockMovement] = []

    def list_by_product(self, product_id: UUID) -> list[StockMovement]:
        return [m for m in self._items if m.product_id == product_id]

    def save(self, movement: StockMovement, commit: bool = True) -> StockMovement:
        _ = commit
        self._items.append(movement)
        return movement


def build_catalog_service() -> tuple[CatalogService, InMemoryProductRepository]:
    prod_repo = InMemoryProductRepository()
    service = CatalogService(
        category_repo=InMemoryCategoryRepository(),
        product_repo=prod_repo,
        stock_movement_repo=InMemoryStockMovementRepository(),
    )
    return service, prod_repo


def test_product_auto_calculates_sale_price_and_allows_manual_rounding() -> None:
    cat_id = uuid4()
    auto_product = Product(
        code=" 101 ",
        name=" Alfajor Triple ",
        category_id=cat_id,
        cost_price_1=Decimal("700.00"),
        cost_price_2=Decimal("720.00"),
        margin_percent=Decimal("30.00"),
    )
    assert auto_product.code == "101"
    # Margen 30% sobre Precio de Venta: 700 / (1 - 0.30) = 1000.00
    assert auto_product.suggested_sale_price == Decimal("1000.00")
    assert auto_product.sale_price == Decimal("1000.00")
    assert auto_product.sale_margin_percent == Decimal("30.00")

    rounded_product = Product(
        code="102",
        name="Gaseosa 500ml",
        category_id=cat_id,
        cost_price_1=Decimal("700.00"),
        margin_percent=Decimal("30.00"),
        sale_price=Decimal("1050.00"),
    )
    assert rounded_product.suggested_sale_price == Decimal("1000.00")
    assert rounded_product.sale_price == Decimal("1050.00")
    assert rounded_product.sale_margin_percent == Decimal("33.33")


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


def test_catalog_service_creates_product_and_records_kardex() -> None:
    service, _ = build_catalog_service()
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
    # Costo 500 c/35% s/venta -> 500 / 0.65 = 769.23; precio manual 700 -> margen s/venta = 28.57%
    assert prod.suggested_sale_price == Decimal("769.23")
    assert prod.sale_price == Decimal("700.00")
    assert prod.margin_percent == Decimal("28.57")

    movements = service.list_stock_movements(prod.id)
    assert len(movements) == 1
    assert movements[0].quantity_delta == 24

    adjusted = service.adjust_stock(
        prod.id,
        AdjustStockRequestDto(quantity_delta=-4, notes="Envase roto"),
        actor_id=actor_id,
    )
    assert adjusted.current_stock == 20
    assert len(service.list_stock_movements(prod.id)) == 2

    negative_adj = service.adjust_stock(
        prod.id,
        AdjustStockRequestDto(quantity_delta=-25, notes="Diferencia a recontar"),
        actor_id=actor_id,
    )
    assert negative_adj.current_stock == -5


def test_catalog_service_update_delete_and_error_paths() -> None:
    service, prod_repo = build_catalog_service()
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
    p2 = service.create_product(CreateProductDto(name="Soda Sifón"), actor_id=actor_id)

    with pytest.raises(DuplicateEntityError):
        service.create_product(
            CreateProductDto(code="b01", name="Otra Agua", cost_price_1=Decimal("400")),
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
    assert updated.sale_price == Decimal("600.00")

    # Si p1 figura en pedidos activos, se protege y solo se elimina p2 en lote
    prod_repo.referenced_ids.add(p1.id)
    with pytest.raises(BusinessRuleViolationError):
        service.delete_product(p1.id)

    batch_res = service.batch_delete_products(
        BatchDeleteProductsDto(product_ids=[p1.id, p2.id])
    )
    assert batch_res.deleted_count == 1
    assert len(batch_res.skipped_in_use) == 1
    assert len(service.list_products()) == 1

    with pytest.raises(NotFoundError):
        service.get_product(uuid4())


def test_odoo_csv_and_xlsx_import_and_export_roundtrip() -> None:
    service, _ = build_catalog_service()
    actor_id = uuid4()

    # Simular CSV exportado desde Odoo en español con separador ';', ruta de categoria y 'False'
    odoo_csv = (
        "Referencia interna;Nombre;Categoría de producto;Coste;Precio de venta;Cantidad a mano\n"
        "False;Agua oxigenada;All / Saleable / Farmacia;$ 800,00;$ 1.100,00;12,00\n"
        "AG-02;Agujas Indio;Mercería;350,50;600,00;-2,00\n"
    ).encode("utf-8-sig")

    res_csv = service.import_products(
        ImportProductsFileDto(
            filename="odoo_export.csv",
            content_base64=base64.b64encode(odoo_csv).decode("ascii"),
        ),
        actor_id=actor_id,
    )
    assert res_csv.created_count == 2
    assert res_csv.categories_created_count == 2

    prods = {p.name: p for p in service.list_products()}
    assert prods["Agua oxigenada"].code == "1"
    assert prods["Agua oxigenada"].category_name == "Farmacia"
    assert prods["Agua oxigenada"].cost_price_1 == Decimal("800.00")
    assert prods["Agua oxigenada"].sale_price == Decimal("1100.00")
    assert prods["Agua oxigenada"].current_stock == 12
    assert prods["Agujas Indio"].code == "AG-02"
    assert prods["Agujas Indio"].current_stock == -2

    # Exportar a XLSX y reimportar actualizando un precio y agregando un tercer producto
    xlsx_bytes, media_type, fname = service.export_products("xlsx")
    assert "spreadsheetml" in media_type
    assert fname.endswith(".xlsx")

    custom_xlsx = write_xlsx_bytes(
        ["Código", "Nombre", "Categoría", "Costo 1", "Precio de venta", "Stock"],
        [
            ["1", "Agua oxigenada", "Farmacia", Decimal("900.00"), Decimal("1250.00"), 20],
            ["", "Agujas canastita", "Mercería", Decimal("400.00"), Decimal("700.00"), 5],
        ],
    )
    res_xlsx = service.import_products(
        ImportProductsFileDto(
            filename="actualizacion.xlsx",
            content_base64=base64.b64encode(custom_xlsx).decode("ascii"),
            update_existing=True,
        ),
        actor_id=actor_id,
    )
    assert res_xlsx.updated_count == 1
    assert res_xlsx.created_count == 1

    refreshed = {p.name: p for p in service.list_products()}
    assert refreshed["Agua oxigenada"].sale_price == Decimal("1250.00")
    assert refreshed["Agua oxigenada"].current_stock == 20
    assert refreshed["Agujas canastita"].code == "2"

    csv_export, csv_type, _ = service.export_products("csv")
    assert "text/csv" in csv_type
    assert "Agujas canastita" in csv_export.decode("utf-8-sig")
