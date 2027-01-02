"""Casos de uso de Categorías, Catálogo, Eliminación e Importación/Exportación Odoo (#19)."""

import base64
import binascii
from decimal import Decimal
from typing import Literal
from uuid import UUID

from app.application.dtos.catalog_dto import (
    AdjustStockRequestDto,
    BatchDeleteProductsDto,
    BatchDeleteProductsResultDto,
    CategoryResponseDto,
    CreateCategoryDto,
    CreateProductDto,
    ImportProductsFileDto,
    ImportProductsResultDto,
    MassPriceUpdatePreviewItemDto,
    MassPriceUpdateRequestDto,
    MassPriceUpdateResponseDto,
    ProductResponseDto,
    StockMovementResponseDto,
    UpdateCategoryDto,
    UpdateProductDto,
)
from app.application.interfaces.catalog_repository import (
    CategoryRepository,
    ProductRepository,
    StockMovementRepository,
)
from app.application.services.product_tabular_io import (
    parse_product_table,
    write_csv_bytes,
    write_xlsx_bytes,
)
from app.domain.entities.catalog import (
    Category,
    Product,
    StockMovement,
    quantize_money,
    round_commercial_sale_price,
)
from app.domain.enums import MassPriceUpdateTarget, StockMovementType
from app.domain.exceptions import (
    BusinessRuleViolationError,
    DuplicateEntityError,
    NotFoundError,
)

UNCATEGORIZED_LABEL = "Sin categoría"
EXPORT_FIELD_LABELS: dict[str, str] = {
    "code": "Código",
    "name": "Nombre",
    "full_category": "Categoría de producto",
    "category": "Categoría",
    "subcategory": "Subcategoría",
    "current_stock": "Cantidad a mano",
    "cost_price_1": "Costo 1",
    "cost_price_2": "Costo 2",
    "margin_percent": "Margen %",
    "sale_price": "Precio de venta",
    "vat_rate": "IVA %",
}
DEFAULT_EXPORT_FIELDS: tuple[str, ...] = (
    "code",
    "name",
    "full_category",
    "current_stock",
    "cost_price_1",
    "cost_price_2",
    "margin_percent",
    "sale_price",
    "vat_rate",
)


class CatalogService:
    """Orquesta categorías, productos, eliminación segura e importación/exportación Odoo."""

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
        all_cats = self._category_repo.list_all()
        cats_by_id = {c.id: c for c in all_cats}

        parent: Category | None = None
        if dto.parent_id is not None:
            parent = cats_by_id.get(dto.parent_id)
            if parent is None:
                raise NotFoundError("La categoría padre seleccionada no existe.")

        for existing in all_cats:
            if (
                existing.parent_id == dto.parent_id
                and existing.name.lower() == clean_name.lower()
            ):
                raise DuplicateEntityError(
                    f"Ya existe una categoría llamada '{clean_name}' en ese nivel."
                )

        saved = self._category_repo.save(
            Category(name=clean_name, parent_id=dto.parent_id)
        )
        cats_by_id[saved.id] = saved
        return self._to_category_dto(saved, cats_by_id)

    def update_category(
        self, category_id: UUID, dto: UpdateCategoryDto
    ) -> CategoryResponseDto:
        all_cats = self._category_repo.list_all()
        cats_by_id = {c.id: c for c in all_cats}
        target = cats_by_id.get(category_id)
        if target is None:
            raise NotFoundError("La categoría seleccionada no existe.")

        clean_name = dto.name.strip()
        if dto.parent_id is not None:
            if dto.parent_id == category_id:
                raise BusinessRuleViolationError(
                    "Una categoría no puede ser subcategoría de sí misma."
                )
            if dto.parent_id not in cats_by_id:
                raise NotFoundError("La categoría padre seleccionada no existe.")
            cursor = cats_by_id.get(dto.parent_id)
            visited: set[UUID] = set()
            while cursor is not None and cursor.parent_id is not None:
                if cursor.parent_id == category_id or cursor.id in visited:
                    raise BusinessRuleViolationError(
                        "No se puede crear una jerarquía circular entre categorías."
                    )
                visited.add(cursor.id)
                cursor = cats_by_id.get(cursor.parent_id)

        for existing in all_cats:
            if (
                existing.id != category_id
                and existing.parent_id == dto.parent_id
                and existing.name.lower() == clean_name.lower()
            ):
                raise DuplicateEntityError(
                    f"Ya existe otra categoría llamada '{clean_name}' en ese nivel."
                )

        target.update_details(name=clean_name, parent_id=dto.parent_id)
        saved = self._category_repo.save(target)
        cats_by_id[saved.id] = saved
        return self._to_category_dto(saved, cats_by_id)

    def list_categories(self) -> list[CategoryResponseDto]:
        all_cats = self._category_repo.list_all()
        cats_by_id = {c.id: c for c in all_cats}
        dtos = [self._to_category_dto(c, cats_by_id) for c in all_cats]
        dtos.sort(key=lambda c: c.full_name.lower())
        return dtos

    def delete_category(self, category_id: UUID) -> None:
        """Elimina una categoría dejando sus productos asociados como 'Sin categoría'."""
        category = self._category_repo.get_by_id(category_id)
        if category is None:
            raise NotFoundError("La categoría seleccionada no existe.")
        self._category_repo.delete(category.id)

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
            vat_rate=dto.vat_rate,
            current_stock=0,
        )

        if dto.initial_stock != 0:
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
            vat_rate=dto.vat_rate,
            current_stock=existing.current_stock,
            is_active=dto.is_active,
            created_at=existing.created_at,
        )
        saved = self._product_repo.save(updated_entity, commit=True)
        return ProductResponseDto.from_entity(saved, category_name=category_name)

    def delete_product(self, product_id: UUID) -> None:
        """Elimina físicamente un producto si no está vinculado a pedidos activos o entregados."""
        product = self._require_product(product_id)
        if self._product_repo.has_active_order_references(product.id):
            raise BusinessRuleViolationError(
                f"No se puede eliminar '{product.name}' porque figura en pedidos registrados."
            )
        self._product_repo.delete(product.id, commit=True)

    def batch_delete_products(
        self, dto: BatchDeleteProductsDto
    ) -> BatchDeleteProductsResultDto:
        """Elimina por lote los productos seleccionados, omitiendo los usados en facturas."""
        unique_ids = list(dict.fromkeys(dto.product_ids))
        # Consultas en bloque (no una por producto) para soportar catálogos de cientos de ítems
        products = self._product_repo.get_many_by_ids(unique_ids)
        if not products:
            raise NotFoundError("Ninguno de los productos seleccionados existe.")

        in_use_ids = self._product_repo.find_ids_with_active_order_references(
            [p.id for p in products]
        )
        skipped_in_use = [f"{p.code} - {p.name}" for p in products if p.id in in_use_ids]
        deletable_ids = [p.id for p in products if p.id not in in_use_ids]

        if deletable_ids:
            self._product_repo.delete_many(deletable_ids)

        return BatchDeleteProductsResultDto(
            deleted_count=len(deletable_ids),
            skipped_in_use=skipped_in_use,
        )

    def import_products(
        self, dto: ImportProductsFileDto, actor_id: UUID
    ) -> ImportProductsResultDto:
        """Importa productos desde Excel (.xlsx) o CSV (.csv) exportados de Odoo o planillas."""
        raw_b64 = dto.content_base64.strip()
        if "," in raw_b64 and raw_b64.lower().startswith("data:"):
            raw_b64 = raw_b64.split(",", 1)[1]
        try:
            raw_bytes = base64.b64decode(raw_b64, validate=False)
        except (binascii.Error, ValueError) as exc:
            raise BusinessRuleViolationError(
                "No se pudo decodificar el archivo seleccionado."
            ) from exc

        rows, warnings = parse_product_table(dto.filename, raw_bytes)

        all_existing_cats = self._category_repo.list_all()
        cats_by_parent_and_name: dict[tuple[UUID | None, str], Category] = {
            (c.parent_id, c.name.lower()): c for c in all_existing_cats
        }
        existing_products = self._product_repo.list_all()
        by_code: dict[str, Product] = {p.code.upper(): p for p in existing_products}
        by_name: dict[str, Product] = {p.name.lower(): p for p in existing_products}
        used_codes: set[str] = set(by_code.keys())

        numeric_codes = [int(c) for c in used_codes if c.isdigit()]
        next_num = (max(numeric_codes) + 1) if numeric_codes else 1

        def allocate_sequential_code() -> str:
            nonlocal next_num
            while str(next_num) in used_codes:
                next_num += 1
            allocated = str(next_num)
            used_codes.add(allocated)
            next_num += 1
            return allocated

        created_count = 0
        updated_count = 0
        categories_created = 0

        for item in rows:
            cat_id: UUID | None = None
            if item.category_name:
                parts = [seg.strip() for seg in item.category_name.split("/") if seg.strip()]
                parent_id_cursor: UUID | None = None
                for part in parts:
                    lookup = (parent_id_cursor, part.lower())
                    cat = cats_by_parent_and_name.get(lookup)
                    if cat is None:
                        cat = self._category_repo.save(
                            Category(name=part[:80], parent_id=parent_id_cursor)
                        )
                        cats_by_parent_and_name[lookup] = cat
                        categories_created += 1
                    parent_id_cursor = cat.id
                cat_id = parent_id_cursor

            target: Product | None = None
            if item.code:
                target = by_code.get(item.code.upper())
            if target is None and not item.code:
                target = by_name.get(item.name.lower())

            if target is not None:
                if not dto.update_existing:
                    continue
                resolved_cat = cat_id if item.category_name else target.category_id
                resolved_cost2 = (
                    item.cost_price_2 if item.cost_price_2 is not None else target.cost_price_2
                )
                resolved_sale = (
                    item.sale_price
                    if item.sale_price is not None
                    else (
                        None
                        if item.cost_price_1 > Decimal("0") and item.margin_percent > Decimal("0")
                        else target.sale_price
                    )
                )
                updated_prod = Product(
                    id=target.id,
                    code=target.code,
                    name=item.name,
                    category_id=resolved_cat,
                    cost_price_1=item.cost_price_1,
                    cost_price_2=resolved_cost2,
                    margin_percent=item.margin_percent,
                    sale_price=resolved_sale,
                    vat_rate=item.vat_rate,
                    current_stock=target.current_stock,
                    is_active=True,
                    created_at=target.created_at,
                )
                if item.stock is not None and item.stock != updated_prod.current_stock:
                    delta = item.stock - updated_prod.current_stock
                    resulting = updated_prod.apply_stock_delta(delta)
                    saved_u = self._product_repo.save(updated_prod, commit=False)
                    self._stock_movement_repo.save(
                        StockMovement(
                            product_id=saved_u.id,
                            movement_type=StockMovementType.MANUAL_ADJUSTMENT,
                            quantity_delta=delta,
                            resulting_stock=resulting,
                            created_by_id=actor_id,
                            notes="Ajuste por importación de catálogo",
                        ),
                        commit=False,
                    )
                else:
                    saved_u = self._product_repo.save(updated_prod, commit=False)

                by_code[saved_u.code.upper()] = saved_u
                by_name[saved_u.name.lower()] = saved_u
                updated_count += 1
            else:
                if item.code and item.code.upper() not in used_codes:
                    assigned_code = item.code.upper()
                    used_codes.add(assigned_code)
                else:
                    assigned_code = allocate_sequential_code()

                new_prod = Product(
                    code=assigned_code,
                    name=item.name,
                    category_id=cat_id,
                    cost_price_1=item.cost_price_1,
                    cost_price_2=item.cost_price_2,
                    margin_percent=item.margin_percent,
                    sale_price=item.sale_price,
                    vat_rate=item.vat_rate,
                    current_stock=0,
                )
                if item.stock is not None and item.stock != 0:
                    resulting = new_prod.apply_stock_delta(item.stock)
                    saved_n = self._product_repo.save(new_prod, commit=False)
                    self._stock_movement_repo.save(
                        StockMovement(
                            product_id=saved_n.id,
                            movement_type=StockMovementType.MANUAL_ADJUSTMENT,
                            quantity_delta=item.stock,
                            resulting_stock=resulting,
                            created_by_id=actor_id,
                            notes="Stock inicial por importación de catálogo",
                        ),
                        commit=False,
                    )
                else:
                    saved_n = self._product_repo.save(new_prod, commit=False)

                by_code[saved_n.code.upper()] = saved_n
                by_name[saved_n.name.lower()] = saved_n
                created_count += 1

        if created_count > 0 or updated_count > 0:
            self._product_repo.commit()

        return ImportProductsResultDto(
            created_count=created_count,
            updated_count=updated_count,
            categories_created_count=categories_created,
            warnings=warnings,
        )

    def export_products(
        self,
        export_format: Literal["xlsx", "csv"] = "xlsx",
        category_id: UUID | None = None,
        search: str | None = None,
        fields: list[str] | None = None,
    ) -> tuple[bytes, str, str]:
        """Exporta el catálogo seleccionando dinámicamente qué columnas incluir (#62)."""
        selected_fields: list[str] = []
        if fields:
            for raw_f in fields:
                key = raw_f.strip()
                if key in EXPORT_FIELD_LABELS and key not in selected_fields:
                    selected_fields.append(key)
            if not selected_fields:
                raise BusinessRuleViolationError(
                    "Seleccioná al menos un campo válido para exportar la lista de productos."
                )
        else:
            selected_fields = list(DEFAULT_EXPORT_FIELDS)

        all_cats = self._category_repo.list_all()
        cats_by_id = {c.id: c for c in all_cats}
        products = self.list_products(category_id=category_id, search=search)
        products_sorted = sorted(
            products,
            key=lambda p: (0, int(p.code)) if p.code.isdigit() else (1, p.code),
        )

        headers = [EXPORT_FIELD_LABELS[k] for k in selected_fields]
        rows: list[list[str | int | Decimal]] = []
        for p in products_sorted:
            root_cat_name = ""
            sub_cat_name = ""
            if p.category_id is not None and p.category_id in cats_by_id:
                cat_obj = cats_by_id[p.category_id]
                if cat_obj.parent_id and cat_obj.parent_id in cats_by_id:
                    root_cat_name = cats_by_id[cat_obj.parent_id].name
                    sub_cat_name = cat_obj.name
                else:
                    root_cat_name = cat_obj.name

            cell_map: dict[str, str | int | Decimal] = {
                "code": p.code,
                "name": p.name,
                "full_category": "" if p.category_id is None else p.category_name,
                "category": root_cat_name,
                "subcategory": sub_cat_name,
                "current_stock": p.current_stock,
                "cost_price_1": p.cost_price_1,
                "cost_price_2": p.cost_price_2 if p.cost_price_2 is not None else "",
                "margin_percent": p.margin_percent,
                "sale_price": p.sale_price,
                "vat_rate": p.vat_rate,
            }
            rows.append([cell_map[k] for k in selected_fields])

        if export_format == "csv":
            return (
                write_csv_bytes(headers, rows),
                "text/csv; charset=utf-8",
                "productos_districloud.csv",
            )
        return (
            write_xlsx_bytes(headers, rows),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "productos_districloud.xlsx",
        )

    def get_product(self, product_id: UUID) -> ProductResponseDto:
        product = self._require_product(product_id)
        _, category_name = self._resolve_optional_category(product.category_id)
        return ProductResponseDto.from_entity(product, category_name=category_name)

    def list_products(
        self,
        category_id: UUID | None = None,
        search: str | None = None,
    ) -> list[ProductResponseDto]:
        all_cats = self._category_repo.list_all()
        cats_by_id = {c.id: c for c in all_cats}
        full_names = {
            c.id: self._compute_category_full_name(c, cats_by_id) for c in all_cats
        }

        if category_id is not None:
            subtree_ids = self._collect_subtree_category_ids(category_id, all_cats)
            products = self._product_repo.list_all(
                search=search,
                category_ids=subtree_ids,
            )
        else:
            products = self._product_repo.list_all(search=search)

        return [
            ProductResponseDto.from_entity(
                p,
                category_name=(
                    full_names.get(p.category_id, UNCATEGORIZED_LABEL)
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

    def mass_update_prices(
        self, dto: MassPriceUpdateRequestDto
    ) -> MassPriceUpdateResponseDto:
        """Aplica o previsualiza un ajuste porcentual masivo de precios/costos (#60)."""
        pct = quantize_money(Decimal(dto.percentage))
        if pct == Decimal("0.00"):
            raise BusinessRuleViolationError(
                "El porcentaje de actualización masiva debe ser distinto de 0%."
            )

        if dto.category_id is not None and self._category_repo.get_by_id(dto.category_id) is None:
            raise NotFoundError("La categoría seleccionada para el ajuste masivo no existe.")

        all_cats = self._category_repo.list_all()
        cats_by_id = {c.id: c for c in all_cats}
        categories_map = {
            c.id: self._compute_category_full_name(c, cats_by_id) for c in all_cats
        }
        subtree_set = (
            set(self._collect_subtree_category_ids(dto.category_id, all_cats))
            if dto.category_id is not None
            else None
        )
        if dto.product_ids:
            unique_ids = list(dict.fromkeys(dto.product_ids))
            candidates = self._product_repo.get_many_by_ids(unique_ids)
            if subtree_set is not None:
                candidates = [p for p in candidates if p.category_id in subtree_set]
        elif subtree_set is not None:
            candidates = self._product_repo.list_all(category_ids=list(subtree_set))
        else:
            candidates = self._product_repo.list_all()

        candidates.sort(key=lambda p: (p.code.lower(), p.name.lower()))
        multiplier = Decimal("1") + (pct / Decimal("100"))

        preview_items: list[MassPriceUpdatePreviewItemDto] = []
        updated_count = 0

        for prod in candidates:
            assert prod.sale_price is not None
            prev_c1 = prod.cost_price_1
            prev_c2 = prod.cost_price_2
            prev_sale = prod.sale_price

            new_c1 = prev_c1
            new_c2 = prev_c2
            new_sale = prev_sale

            if dto.target == MassPriceUpdateTarget.SALE_PRICE:
                raw_sale = max(Decimal("0.00"), quantize_money(prev_sale * multiplier))
                new_sale = (
                    round_commercial_sale_price(raw_sale)
                    if dto.round_commercial
                    else raw_sale
                )
            elif dto.target == MassPriceUpdateTarget.COST_1_AND_SALE:
                new_c1 = max(Decimal("0.00"), quantize_money(prev_c1 * multiplier))
                suggested = Product.calculate_suggested_sale_price(
                    new_c1, prod.margin_percent
                )
                new_sale = (
                    round_commercial_sale_price(suggested)
                    if dto.round_commercial
                    else suggested
                )
            elif dto.target == MassPriceUpdateTarget.COST_2:
                if prev_c2 is not None:
                    new_c2 = max(Decimal("0.00"), quantize_money(prev_c2 * multiplier))

            changed = (
                new_c1 != prev_c1 or new_c2 != prev_c2 or new_sale != prev_sale
            )
            if changed:
                updated_count += 1
                if not dto.dry_run:
                    prod.cost_price_1 = new_c1
                    prod.cost_price_2 = new_c2
                    prod.sale_price = new_sale
                    self._product_repo.save(prod, commit=False)

            cat_label = (
                categories_map.get(prod.category_id, UNCATEGORIZED_LABEL)
                if prod.category_id
                else UNCATEGORIZED_LABEL
            )
            preview_items.append(
                MassPriceUpdatePreviewItemDto(
                    product_id=prod.id,
                    product_code=prod.code,
                    product_name=prod.name,
                    category_name=cat_label,
                    previous_cost_1=prev_c1,
                    new_cost_1=new_c1,
                    previous_cost_2=prev_c2,
                    new_cost_2=new_c2,
                    previous_sale_price=prev_sale,
                    new_sale_price=new_sale,
                )
            )

        if not dto.dry_run and updated_count > 0:
            self._product_repo.commit()

        return MassPriceUpdateResponseDto(
            dry_run=dto.dry_run,
            target=dto.target,
            percentage=pct,
            round_commercial=dto.round_commercial,
            matched_count=len(candidates),
            updated_count=updated_count,
            items=preview_items,
        )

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
        all_cats = self._category_repo.list_all()
        cats_by_id = {c.id: c for c in all_cats}
        category = cats_by_id.get(category_id)
        if category is None:
            raise NotFoundError("La categoría seleccionada no existe.")
        return category.id, self._compute_category_full_name(category, cats_by_id)

    def _compute_category_full_name(
        self, category: Category, cats_by_id: dict[UUID, Category]
    ) -> str:
        parts = [category.name]
        visited = {category.id}
        parent_id = category.parent_id
        while parent_id is not None and parent_id in cats_by_id and parent_id not in visited:
            visited.add(parent_id)
            parent = cats_by_id[parent_id]
            parts.append(parent.name)
            parent_id = parent.parent_id
        return " / ".join(reversed(parts))

    def _to_category_dto(
        self, category: Category, cats_by_id: dict[UUID, Category]
    ) -> CategoryResponseDto:
        parent = cats_by_id.get(category.parent_id) if category.parent_id else None
        return CategoryResponseDto.from_entity(
            category,
            parent_name=parent.name if parent else None,
            full_name=self._compute_category_full_name(category, cats_by_id),
        )

    def _collect_subtree_category_ids(
        self, root_id: UUID, all_cats: list[Category]
    ) -> list[UUID]:
        children_by_parent: dict[UUID, list[UUID]] = {}
        for cat in all_cats:
            if cat.parent_id is not None:
                children_by_parent.setdefault(cat.parent_id, []).append(cat.id)

        collected: list[UUID] = []
        queue = [root_id]
        seen: set[UUID] = set()
        while queue:
            curr = queue.pop(0)
            if curr in seen:
                continue
            seen.add(curr)
            collected.append(curr)
            queue.extend(children_by_parent.get(curr, []))
        return collected

    def _require_product(self, product_id: UUID) -> Product:
        product = self._product_repo.get_by_id(product_id)
        if product is None:
            raise NotFoundError("El producto solicitado no existe.")
        return product
