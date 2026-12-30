"""Casos de uso de Proveedores y Pedidos de Compra conectados a Stock y Cajas (HU-02, #15)."""

import base64
import binascii
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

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
from app.application.interfaces.cash_repository import (
    CashAccountRepository,
    CashMovementRepository,
    ExpenseCategoryRepository,
)
from app.application.interfaces.catalog_repository import (
    ProductRepository,
    StockMovementRepository,
)
from app.application.interfaces.purchase_repository import (
    PurchaseOrderRepository,
    SupplierRepository,
)
from app.application.interfaces.settings_repository import SystemSettingsRepository
from app.application.services.cash_service import MERCHANDISE_EXPENSE_CATEGORY_NAME
from app.application.services.party_tabular_io import parse_party_table
from app.application.services.product_tabular_io import write_csv_bytes, write_xlsx_bytes
from app.domain.entities.cash import CashMovement, ExpenseCategory
from app.domain.entities.catalog import (
    Product,
    StockMovement,
    quantize_money,
    round_commercial_sale_price,
)
from app.domain.entities.promotions import ARGENTINA_TZ
from app.domain.entities.purchases import PurchaseOrder, PurchaseOrderLine, Supplier
from app.domain.enums import (
    CashMovementType,
    OrderDeliveryStatus,
    PaymentStatus,
    StockMovementType,
)
from app.domain.exceptions import (
    BusinessRuleViolationError,
    DuplicateEntityError,
    NotFoundError,
)


def _matches_purchase_search(
    order: PurchaseOrder,
    supplier_name: str,
    products_info: dict[UUID, tuple[str, str]],
    term: str,
) -> bool:
    needle = term.lower()
    if needle in order.order_number.lower() or needle in supplier_name.lower():
        return True
    if order.notes and needle in order.notes.lower():
        return True
    for line in order.lines:
        code, name = products_info.get(line.product_id, ("", ""))
        if needle in code.lower() or needle in name.lower():
            return True
    return False


class PurchaseService:
    """Orquesta Proveedores, Pedidos de Compra, acciones masivas, Stock y pagos desde Caja."""

    def __init__(
        self,
        supplier_repo: SupplierRepository,
        order_repo: PurchaseOrderRepository,
        product_repo: ProductRepository,
        stock_movement_repo: StockMovementRepository,
        cash_account_repo: CashAccountRepository,
        cash_movement_repo: CashMovementRepository,
        expense_category_repo: ExpenseCategoryRepository | None = None,
        settings_repo: SystemSettingsRepository | None = None,
    ) -> None:
        self._supplier_repo = supplier_repo
        self._order_repo = order_repo
        self._product_repo = product_repo
        self._stock_movement_repo = stock_movement_repo
        self._cash_account_repo = cash_account_repo
        self._cash_movement_repo = cash_movement_repo
        self._expense_category_repo = expense_category_repo
        self._settings_repo = settings_repo

    def create_supplier(self, dto: CreateSupplierDto) -> SupplierResponseDto:
        clean_name = dto.name.strip()
        if self._supplier_repo.get_by_name(clean_name) is not None:
            raise DuplicateEntityError(f"Ya existe un proveedor llamado '{clean_name}'.")
        saved = self._supplier_repo.save(
            Supplier(
                name=clean_name,
                city=dto.city,
                tax_id=dto.tax_id,
                tax_condition=dto.tax_condition,
            )
        )
        return SupplierResponseDto.from_entity(saved)

    def rename_supplier(
        self, supplier_id: UUID, dto: RenameSupplierDto
    ) -> SupplierResponseDto:
        supplier = self._require_supplier(supplier_id)
        clean_name = dto.name.strip()
        existing = self._supplier_repo.get_by_name(clean_name)
        if existing is not None and existing.id != supplier.id:
            raise DuplicateEntityError(f"Ya existe otro proveedor llamado '{clean_name}'.")
        supplier.update_details(
            clean_name,
            tax_id=dto.tax_id,
            tax_condition=dto.tax_condition,
            city=dto.city,
        )
        saved = self._supplier_repo.save(supplier)
        return SupplierResponseDto.from_entity(saved)

    def list_suppliers(self) -> list[SupplierResponseDto]:
        return [SupplierResponseDto.from_entity(s) for s in self._supplier_repo.list_all()]

    def export_suppliers(
        self, export_format: Literal["xlsx", "csv"] = "xlsx"
    ) -> tuple[bytes, str, str]:
        """Exporta la lista completa de proveedores y sus saldos pendientes a pagar."""
        suppliers = self._supplier_repo.list_all()
        balances: dict[UUID, Decimal] = {}
        for order in self._order_repo.list_all():
            if order.delivery_status != OrderDeliveryStatus.CANCELLED:
                prev = balances.get(order.supplier_id, Decimal("0.00"))
                balances[order.supplier_id] = quantize_money(prev + order.remaining_amount)

        headers = [
            "Proveedor",
            "CUIT",
            "Condición IVA",
            "Ciudad",
            "Saldo Pendiente a Pagar",
            "Fecha de Alta",
        ]
        rows: list[list[str | int | Decimal]] = [
            [
                s.name,
                s.tax_id or "",
                s.tax_condition.value if s.tax_condition else "",
                s.city or "",
                balances.get(s.id, Decimal("0.00")),
                s.created_at.strftime("%Y-%m-%d"),
            ]
            for s in suppliers
        ]
        if export_format == "csv":
            return (
                write_csv_bytes(headers, rows),
                "text/csv; charset=utf-8",
                "proveedores_districloud.csv",
            )
        return (
            write_xlsx_bytes(headers, rows, sheet_name="Proveedores"),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "proveedores_districloud.xlsx",
        )

    def import_suppliers(self, dto: ImportPartiesFileDto) -> ImportPartiesResultDto:
        """Importa proveedores desde archivo Excel (.xlsx) o CSV (.csv)."""
        try:
            raw_bytes = base64.b64decode(dto.content_base64, validate=False)
        except (binascii.Error, ValueError) as exc:
            raise BusinessRuleViolationError(
                "El contenido del archivo de proveedores no es un Base64 válido."
            ) from exc

        rows, warnings = parse_party_table(
            dto.filename, raw_bytes, entity_label="proveedores"
        )
        existing_all = self._supplier_repo.list_all()
        by_name = {s.name.lower(): s for s in existing_all}
        by_tax = {s.tax_id: s for s in existing_all if s.tax_id}

        created = 0
        updated = 0
        skipped = 0

        for row in rows:
            target = (by_tax.get(row.tax_id) if row.tax_id else None) or by_name.get(
                row.name.lower()
            )
            if target is not None:
                if not dto.update_existing:
                    skipped += 1
                    continue
                new_name = target.name
                name_conflict = by_name.get(row.name.lower())
                if name_conflict is None or name_conflict.id == target.id:
                    new_name = row.name
                old_key = target.name.lower()
                target.update_details(
                    new_name,
                    tax_id=row.tax_id if row.tax_id is not None else target.tax_id,
                    tax_condition=(
                        row.tax_condition
                        if row.tax_condition is not None
                        else target.tax_condition
                    ),
                    city=row.city if row.city is not None else target.city,
                )
                saved = self._supplier_repo.save(target)
                by_name.pop(old_key, None)
                by_name[saved.name.lower()] = saved
                if saved.tax_id:
                    by_tax[saved.tax_id] = saved
                updated += 1
            else:
                if row.name.lower() in by_name:
                    skipped += 1
                    continue
                saved = self._supplier_repo.save(
                    Supplier(
                        name=row.name,
                        city=row.city,
                        tax_id=row.tax_id,
                        tax_condition=row.tax_condition,
                    )
                )
                by_name[saved.name.lower()] = saved
                if saved.tax_id:
                    by_tax[saved.tax_id] = saved
                created += 1

        return ImportPartiesResultDto(
            created_count=created,
            updated_count=updated,
            skipped_count=skipped,
            warnings=warnings[:30],
        )

    def delete_supplier(self, supplier_id: UUID) -> None:
        """Elimina un proveedor si no tiene pedidos de compra activos o con pagos."""
        supplier = self._require_supplier(supplier_id)
        if self._supplier_repo.has_active_orders(supplier.id):
            raise BusinessRuleViolationError(
                f"No se puede eliminar al proveedor '{supplier.name}' "
                "porque tiene pedidos de compra registrados."
            )
        self._supplier_repo.delete(supplier.id)

    def create_purchase_order(
        self, dto: CreatePurchaseOrderDto, actor_id: UUID
    ) -> PurchaseOrderResponseDto:
        if dto.initial_status not in (
            OrderDeliveryStatus.DRAFT,
            OrderDeliveryStatus.CONFIRMED,
        ):
            raise BusinessRuleViolationError(
                "Un nuevo pedido de compra solo puede iniciar en estado Borrador o Confirmado."
            )
        supplier = self._require_supplier(dto.supplier_id)

        products_by_id: dict[UUID, Product] = {}
        order_lines: list[PurchaseOrderLine] = []

        for line_dto in dto.lines:
            product = self._require_product(line_dto.product_id)
            products_by_id[product.id] = product
            order_lines.append(
                PurchaseOrderLine(
                    product_id=product.id,
                    quantity=line_dto.quantity,
                    unit_cost=line_dto.unit_cost,
                    discount_percent=line_dto.discount_percent,
                    vat_rate=product.vat_rate,
                )
            )

        prefix = self._get_purchase_prefix()
        order = PurchaseOrder(
            supplier_id=supplier.id,
            lines=order_lines,
            created_by_id=actor_id,
            order_number=self._order_repo.next_order_number(prefix=prefix),
            invoice_type=dto.invoice_type,
            delivery_status=dto.initial_status,
            global_discount_percent=dto.global_discount_percent,
            global_discount_amount=dto.global_discount_amount,
            notes=dto.notes,
        )

        # RF-07: Actualización opcional de costo 1 y recálculo opcional de precio de venta
        if dto.update_product_costs:
            for line in order.lines:
                prod = products_by_id[line.product_id]
                if line.unit_cost > Decimal("0.00") and (
                    line.unit_cost != prod.cost_price_1 or dto.recalculate_sale_prices
                ):
                    new_sale_price = (
                        round_commercial_sale_price(
                            Product.calculate_suggested_sale_price(
                                line.unit_cost, prod.margin_percent
                            )
                        )
                        if dto.recalculate_sale_prices
                        else prod.sale_price
                    )
                    updated_prod = Product(
                        id=prod.id,
                        code=prod.code,
                        name=prod.name,
                        category_id=prod.category_id,
                        cost_price_1=line.unit_cost,
                        cost_price_2=prod.cost_price_2,
                        margin_percent=prod.margin_percent,
                        sale_price=new_sale_price,
                        vat_rate=prod.vat_rate,
                        current_stock=prod.current_stock,
                        is_active=prod.is_active,
                        created_at=prod.created_at,
                    )
                    products_by_id[prod.id] = self._product_repo.save(
                        updated_prod, commit=False
                    )

        saved_order = self._order_repo.save(order, commit=True)
        products_info = {pid: (p.code, p.name) for pid, p in products_by_id.items()}
        return PurchaseOrderResponseDto.from_entity(
            saved_order,
            supplier_name=supplier.name,
            products_info=products_info,
            supplier_tax_id=supplier.tax_id,
            supplier_tax_condition=supplier.tax_condition,
        )

    def update_purchase_order(
        self, order_id: UUID, dto: UpdatePurchaseOrderDto
    ) -> PurchaseOrderResponseDto:
        """Actualiza proveedor, líneas y descuentos de una compra aún no entregada."""
        order = self._require_order(order_id)
        supplier = self._require_supplier(dto.supplier_id)

        products_by_id: dict[UUID, Product] = {}
        order_lines: list[PurchaseOrderLine] = []
        for line_dto in dto.lines:
            product = self._require_product(line_dto.product_id)
            products_by_id[product.id] = product
            order_lines.append(
                PurchaseOrderLine(
                    product_id=product.id,
                    quantity=line_dto.quantity,
                    unit_cost=line_dto.unit_cost,
                    discount_percent=line_dto.discount_percent,
                    vat_rate=product.vat_rate,
                )
            )

        order.update_details(
            supplier_id=supplier.id,
            lines=order_lines,
            invoice_type=dto.invoice_type,
            global_discount_percent=dto.global_discount_percent,
            global_discount_amount=dto.global_discount_amount,
            notes=dto.notes,
        )

        if dto.update_product_costs:
            for line in order.lines:
                prod = products_by_id[line.product_id]
                if line.unit_cost > Decimal("0.00") and (
                    line.unit_cost != prod.cost_price_1 or dto.recalculate_sale_prices
                ):
                    new_sale_price = (
                        round_commercial_sale_price(
                            Product.calculate_suggested_sale_price(
                                line.unit_cost, prod.margin_percent
                            )
                        )
                        if dto.recalculate_sale_prices
                        else prod.sale_price
                    )
                    updated_prod = Product(
                        id=prod.id,
                        code=prod.code,
                        name=prod.name,
                        category_id=prod.category_id,
                        cost_price_1=line.unit_cost,
                        cost_price_2=prod.cost_price_2,
                        margin_percent=prod.margin_percent,
                        sale_price=new_sale_price,
                        vat_rate=prod.vat_rate,
                        current_stock=prod.current_stock,
                        is_active=prod.is_active,
                        created_at=prod.created_at,
                    )
                    products_by_id[prod.id] = self._product_repo.save(
                        updated_prod, commit=False
                    )

        saved_order = self._order_repo.save(order, commit=True)
        products_info = {pid: (p.code, p.name) for pid, p in products_by_id.items()}
        return PurchaseOrderResponseDto.from_entity(
            saved_order,
            supplier_name=supplier.name,
            products_info=products_info,
            supplier_tax_id=supplier.tax_id,
            supplier_tax_condition=supplier.tax_condition,
        )

    def confirm_order(self, order_id: UUID) -> PurchaseOrderResponseDto:
        """Confirma un pedido de compra (DRAFT -> CONFIRMED) sin alterar aún el Stock."""
        order = self._require_order(order_id)
        supplier = self._require_supplier(order.supplier_id)
        order.confirm()
        saved_order = self._order_repo.save(order, commit=True)
        return self._to_response_dto(saved_order, supplier=supplier)

    def mark_order_delivered(
        self, order_id: UUID, actor_id: UUID
    ) -> PurchaseOrderResponseDto:
        """Pasa el pedido a DELIVERED y suma todas sus unidades al Stock + Kardex (ACID)."""
        order = self._require_order(order_id)
        supplier = self._require_supplier(order.supplier_id)

        order.mark_delivered()
        products_info: dict[UUID, tuple[str, str]] = {}
        loaded_products: dict[UUID, Product] = {}

        for line in order.lines:
            product = loaded_products.get(line.product_id) or self._require_product(
                line.product_id
            )
            loaded_products[product.id] = product
            resulting_stock = product.apply_stock_delta(line.quantity)
            self._product_repo.save(product, commit=False)
            self._stock_movement_repo.save(
                StockMovement(
                    product_id=product.id,
                    movement_type=StockMovementType.PURCHASE_DELIVERY,
                    quantity_delta=line.quantity,
                    resulting_stock=resulting_stock,
                    created_by_id=actor_id,
                    notes=f"Recepción {order.order_number} ({supplier.name})",
                ),
                commit=False,
            )
            products_info[product.id] = (product.code, product.name)

        saved_order = self._order_repo.save(order, commit=True)
        return PurchaseOrderResponseDto.from_entity(
            saved_order,
            supplier_name=supplier.name,
            products_info=products_info,
            supplier_tax_id=supplier.tax_id,
            supplier_tax_condition=supplier.tax_condition,
        )

    def cancel_order(self, order_id: UUID) -> PurchaseOrderResponseDto:
        order = self._require_order(order_id)
        supplier = self._require_supplier(order.supplier_id)
        order.cancel()
        saved_order = self._order_repo.save(order, commit=True)
        return self._to_response_dto(saved_order, supplier=supplier)

    def delete_order(self, order_id: UUID) -> None:
        """Elimina físicamente un pedido de compra sin revertir el stock ingresado."""
        order = self._require_order(order_id)
        self._order_repo.delete(order.id, commit=True)

    def batch_delete_orders(
        self, dto: BatchPurchaseOrderIdsDto
    ) -> BatchDeletePurchaseOrdersResultDto:
        """Elimina en lote pedidos de compra seleccionados sin revertir el stock."""
        unique_ids = list(dict.fromkeys(dto.order_ids))
        orders = [self._require_order(oid) for oid in unique_ids]
        for order in orders:
            self._order_repo.delete(order.id, commit=False)
        if orders:
            self._order_repo.commit()
        return BatchDeletePurchaseOrdersResultDto(
            deleted_count=len(orders),
            skipped=[],
        )

    def register_order_payment(
        self,
        order_id: UUID,
        dto: RegisterPurchasePaymentDto,
        actor_id: UUID,
    ) -> PurchaseOrderResponseDto:
        """Registra un pago parcial o total restando dinero de la cuenta de Caja elegida (ACID)."""
        order = self._require_order(order_id)
        supplier = self._require_supplier(order.supplier_id)
        account = self._cash_account_repo.get_by_id(dto.cash_account_id)
        if account is None:
            raise NotFoundError("La caja o cuenta seleccionada no existe.")
        if not account.is_active:
            raise BusinessRuleViolationError(
                f"La cuenta '{account.name}' está archivada/inactiva y no admite nuevos pagos."
            )

        order.register_payment(dto.amount)
        resulting_balance = account.debit(dto.amount)
        merch_cat_id = self._ensure_merchandise_expense_category()

        self._cash_account_repo.save(account, commit=False)
        clean_desc = dto.description.strip() if dto.description else ""
        note_detail = f" - {clean_desc}" if clean_desc else ""
        self._cash_movement_repo.save(
            CashMovement(
                cash_account_id=account.id,
                movement_type=CashMovementType.SUPPLIER_PAYMENT,
                amount=dto.amount,
                resulting_balance=resulting_balance,
                created_by_id=actor_id,
                expense_category_id=merch_cat_id,
                purchase_order_id=order.id,
                description=f"Pago {order.order_number} a {supplier.name}{note_detail}",
            ),
            commit=False,
        )
        saved_order = self._order_repo.save(order, commit=True)
        return self._to_response_dto(saved_order, supplier=supplier)

    def batch_confirm_orders(
        self, dto: BatchPurchaseOrderIdsDto
    ) -> BatchPurchaseOperationResultDto:
        """Confirma en lote los pedidos seleccionados (DRAFT -> CONFIRMED; omite ya confirmados)."""
        unique_ids = list(dict.fromkeys(dto.order_ids))
        orders = [self._require_order(oid) for oid in unique_ids]
        for order in orders:
            if order.delivery_status == OrderDeliveryStatus.CANCELLED:
                raise BusinessRuleViolationError(
                    f"El pedido {order.order_number} está cancelado y no puede confirmarse."
                )
            if order.delivery_status == OrderDeliveryStatus.DELIVERED:
                raise BusinessRuleViolationError(
                    f"El pedido {order.order_number} ya fue entregado."
                )

        to_confirm = [o for o in orders if o.delivery_status == OrderDeliveryStatus.DRAFT]
        updated_by_id: dict[UUID, PurchaseOrder] = {o.id: o for o in orders}
        for idx, order in enumerate(to_confirm):
            order.confirm()
            is_last = idx == len(to_confirm) - 1
            updated_by_id[order.id] = self._order_repo.save(order, commit=is_last)

        suppliers_map = {s.id: s.name for s in self._supplier_repo.list_all()}
        products_info = {p.id: (p.code, p.name) for p in self._product_repo.list_all()}
        return BatchPurchaseOperationResultDto(
            processed_count=len(to_confirm),
            orders=[
                PurchaseOrderResponseDto.from_entity(
                    updated_by_id[oid],
                    supplier_name=suppliers_map.get(
                        updated_by_id[oid].supplier_id, "Proveedor"
                    ),
                    products_info=products_info,
                )
                for oid in unique_ids
            ],
        )

    def batch_deliver_orders(
        self, dto: BatchPurchaseOrderIdsDto, actor_id: UUID
    ) -> BatchPurchaseOperationResultDto:
        """Marca como ENTREGADOS los pedidos seleccionados (+Stock + Kardex sin duplicar)."""
        unique_ids = list(dict.fromkeys(dto.order_ids))
        orders = [self._require_order(oid) for oid in unique_ids]
        for order in orders:
            if order.delivery_status == OrderDeliveryStatus.CANCELLED:
                raise BusinessRuleViolationError(
                    f"El pedido {order.order_number} está cancelado y no puede entregarse."
                )

        suppliers_map = {s.id: s.name for s in self._supplier_repo.list_all()}
        to_deliver = [
            o for o in orders if o.delivery_status != OrderDeliveryStatus.DELIVERED
        ]
        loaded_products: dict[UUID, Product] = {}
        updated_by_id: dict[UUID, PurchaseOrder] = {o.id: o for o in orders}

        for idx, order in enumerate(to_deliver):
            sup_name = suppliers_map.get(order.supplier_id, "Proveedor")
            order.mark_delivered()
            for line in order.lines:
                product = loaded_products.get(line.product_id) or self._require_product(
                    line.product_id
                )
                loaded_products[product.id] = product
                resulting_stock = product.apply_stock_delta(line.quantity)
                self._product_repo.save(product, commit=False)
                self._stock_movement_repo.save(
                    StockMovement(
                        product_id=product.id,
                        movement_type=StockMovementType.PURCHASE_DELIVERY,
                        quantity_delta=line.quantity,
                        resulting_stock=resulting_stock,
                        created_by_id=actor_id,
                        notes=f"Recepción masiva {order.order_number} ({sup_name})",
                    ),
                    commit=False,
                )
            is_last = idx == len(to_deliver) - 1
            updated_by_id[order.id] = self._order_repo.save(order, commit=is_last)

        products_info = {p.id: (p.code, p.name) for p in self._product_repo.list_all()}
        return BatchPurchaseOperationResultDto(
            processed_count=len(to_deliver),
            orders=[
                PurchaseOrderResponseDto.from_entity(
                    updated_by_id[oid],
                    supplier_name=suppliers_map.get(
                        updated_by_id[oid].supplier_id, "Proveedor"
                    ),
                    products_info=products_info,
                )
                for oid in unique_ids
            ],
        )

    def batch_pay_orders(
        self, dto: BatchPurchasePaymentDto, actor_id: UUID
    ) -> BatchPurchaseOperationResultDto:
        """Cancela el saldo pendiente de todos los pedidos de compra seleccionados (ACID)."""
        account = self._cash_account_repo.get_by_id(dto.cash_account_id)
        if account is None:
            raise NotFoundError("La caja o cuenta seleccionada no existe.")
        if not account.is_active:
            raise BusinessRuleViolationError(
                f"La cuenta '{account.name}' está archivada/inactiva y no admite nuevos pagos."
            )

        unique_ids = list(dict.fromkeys(dto.order_ids))
        orders = [self._require_order(oid) for oid in unique_ids]
        for order in orders:
            if order.delivery_status == OrderDeliveryStatus.CANCELLED:
                raise BusinessRuleViolationError(
                    f"El pedido {order.order_number} está cancelado y no admite pagos."
                )

        suppliers_map = {s.id: s.name for s in self._supplier_repo.list_all()}
        to_pay = [o for o in orders if o.remaining_amount > Decimal("0.00")]
        clean_desc = dto.description.strip() if dto.description else ""
        note_detail = f" - {clean_desc}" if clean_desc else ""
        updated_by_id: dict[UUID, PurchaseOrder] = {o.id: o for o in orders}

        if to_pay:
            merch_cat_id = self._ensure_merchandise_expense_category()
            for order in to_pay:
                amount = order.remaining_amount
                sup_name = suppliers_map.get(order.supplier_id, "Proveedor")
                order.register_payment(amount)
                resulting_balance = account.debit(amount)
                self._cash_movement_repo.save(
                    CashMovement(
                        cash_account_id=account.id,
                        movement_type=CashMovementType.SUPPLIER_PAYMENT,
                        amount=amount,
                        resulting_balance=resulting_balance,
                        created_by_id=actor_id,
                        expense_category_id=merch_cat_id,
                        purchase_order_id=order.id,
                        description=f"Pago masivo {order.order_number} a {sup_name}{note_detail}",
                    ),
                    commit=False,
                )
                updated_by_id[order.id] = self._order_repo.save(order, commit=False)
            self._cash_account_repo.save(account, commit=True)

        products_info = {p.id: (p.code, p.name) for p in self._product_repo.list_all()}
        return BatchPurchaseOperationResultDto(
            processed_count=len(to_pay),
            orders=[
                PurchaseOrderResponseDto.from_entity(
                    updated_by_id[oid],
                    supplier_name=suppliers_map.get(
                        updated_by_id[oid].supplier_id, "Proveedor"
                    ),
                    products_info=products_info,
                )
                for oid in unique_ids
            ],
        )

    def get_purchase_order(self, order_id: UUID) -> PurchaseOrderResponseDto:
        order = self._require_order(order_id)
        supplier = self._require_supplier(order.supplier_id)
        return self._to_response_dto(order, supplier=supplier)

    def list_purchase_orders(
        self,
        supplier_id: UUID | None = None,
        delivery_status: OrderDeliveryStatus | None = None,
        exclude_cancelled: bool = True,
        payment_status: PaymentStatus | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        search: str | None = None,
    ) -> list[PurchaseOrderResponseDto]:
        if start_date is not None and end_date is not None and start_date > end_date:
            raise BusinessRuleViolationError(
                "La fecha 'Desde' no puede ser posterior a la fecha 'Hasta'."
            )
        suppliers_by_id = {s.id: s for s in self._supplier_repo.list_all()}
        products_info = {p.id: (p.code, p.name) for p in self._product_repo.list_all()}
        orders = self._order_repo.list_all(
            supplier_id=supplier_id,
            delivery_status=delivery_status,
        )

        clean_search = search.strip() if search and search.strip() else None
        filtered: list[PurchaseOrderResponseDto] = []
        for order in orders:
            if (
                exclude_cancelled
                and delivery_status != OrderDeliveryStatus.CANCELLED
                and order.delivery_status == OrderDeliveryStatus.CANCELLED
            ):
                continue
            if payment_status is not None and order.payment_status != payment_status:
                continue
            order_day = order.created_at.astimezone(ARGENTINA_TZ).date()
            if start_date is not None and order_day < start_date:
                continue
            if end_date is not None and order_day > end_date:
                continue
            sup = suppliers_by_id.get(order.supplier_id)
            sup_name = sup.name if sup is not None else "Proveedor"
            if clean_search is not None and not _matches_purchase_search(
                order, sup_name, products_info, clean_search
            ):
                continue
            filtered.append(
                PurchaseOrderResponseDto.from_entity(
                    order,
                    supplier_name=sup_name,
                    products_info=products_info,
                    supplier_tax_id=sup.tax_id if sup is not None else None,
                    supplier_tax_condition=sup.tax_condition if sup is not None else None,
                )
            )
        return filtered

    def _to_response_dto(
        self, order: PurchaseOrder, supplier: Supplier
    ) -> PurchaseOrderResponseDto:
        products_info: dict[UUID, tuple[str, str]] = {}
        for line in order.lines:
            prod = self._product_repo.get_by_id(line.product_id)
            if prod is not None:
                products_info[prod.id] = (prod.code, prod.name)
        return PurchaseOrderResponseDto.from_entity(
            order,
            supplier_name=supplier.name,
            products_info=products_info,
            supplier_tax_id=supplier.tax_id,
            supplier_tax_condition=supplier.tax_condition,
        )

    def _require_supplier(self, supplier_id: UUID) -> Supplier:
        supplier = self._supplier_repo.get_by_id(supplier_id)
        if supplier is None:
            raise NotFoundError("El proveedor seleccionado no existe.")
        return supplier

    def _require_product(self, product_id: UUID) -> Product:
        product = self._product_repo.get_by_id(product_id)
        if product is None:
            raise NotFoundError("Uno de los productos del pedido no existe.")
        return product

    def _require_order(self, order_id: UUID) -> PurchaseOrder:
        order = self._order_repo.get_by_id(order_id)
        if order is None:
            raise NotFoundError("El pedido de compra solicitado no existe.")
        return order

    def _ensure_merchandise_expense_category(self) -> UUID | None:
        if self._expense_category_repo is None:
            return None
        cat = self._expense_category_repo.get_by_name(MERCHANDISE_EXPENSE_CATEGORY_NAME)
        if cat is None:
            cat = self._expense_category_repo.save(
                ExpenseCategory(name=MERCHANDISE_EXPENSE_CATEGORY_NAME)
            )
        return cat.id

    def _get_purchase_prefix(self) -> str:
        if self._settings_repo is None:
            return "P"
        cfg = self._settings_repo.get_singleton()
        return cfg.purchase_order_prefix if cfg is not None else "P"
