"""Contratos de persistencia para Categorías, Productos y Kardex de Stock."""

from typing import Protocol
from uuid import UUID

from app.domain.entities.catalog import Category, Product, StockMovement


class CategoryRepository(Protocol):
    """Repositorio de categorías de productos."""

    def get_by_id(self, category_id: UUID) -> Category | None: ...

    def get_by_name(self, name: str) -> Category | None: ...

    def list_all(self) -> list[Category]: ...

    def save(self, category: Category) -> Category: ...

    def delete(self, category_id: UUID) -> None: ...


class ProductRepository(Protocol):
    """Repositorio del catálogo de productos."""

    def get_by_id(self, product_id: UUID) -> Product | None: ...

    def get_by_code(self, code: str) -> Product | None: ...

    def next_sequential_code(self) -> str: ...

    def list_all(
        self,
        category_id: UUID | None = None,
        search: str | None = None,
    ) -> list[Product]: ...

    def save(self, product: Product, commit: bool = True) -> Product: ...

    def has_active_order_references(self, product_id: UUID) -> bool: ...

    def delete(self, product_id: UUID, commit: bool = True) -> None: ...

    def commit(self) -> None: ...


class StockMovementRepository(Protocol):
    """Repositorio del historial auditable de movimientos de stock (Kardex)."""

    def list_by_product(self, product_id: UUID) -> list[StockMovement]: ...

    def save(self, movement: StockMovement, commit: bool = True) -> StockMovement: ...
