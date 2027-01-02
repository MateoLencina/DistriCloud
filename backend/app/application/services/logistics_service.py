"""Servicio de Aplicación para Logística sin papeles: Picking, Rutas e Inventario Físico (#58)."""

import re
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from app.application.dtos.logistics_dto import (
    ApplyPhysicalInventoryRequestDto,
    ApplyPhysicalInventoryResponseDto,
    BuildLogisticsSheetRequestDto,
    PhysicalInventoryAppliedItemDto,
    PickingOrderAllocationDto,
    PickingSheetItemDto,
    PickingSheetResponseDto,
    RouteCityGroupDto,
    RouteSheetResponseDto,
    RouteStopDto,
    RouteStopItemPreviewDto,
)
from app.application.interfaces.account_repository import CreditNoteRepository
from app.application.interfaces.cash_repository import CashMovementRepository
from app.application.interfaces.catalog_repository import (
    CategoryRepository,
    ProductRepository,
    StockMovementRepository,
)
from app.application.interfaces.sales_repository import (
    CustomerRepository,
    SaleOrderRepository,
)
from app.domain.entities.catalog import Product, StockMovement, quantize_money
from app.domain.entities.sales import Customer, SaleOrder
from app.domain.enums import CashMovementType, OrderDeliveryStatus, StockMovementType
from app.domain.exceptions import BusinessRuleViolationError, NotFoundError

UNCATEGORIZED_LABEL = "Sin categoría"
UNSPECIFIED_CITY_LABEL = "Sin ciudad especificada"
DEFAULT_INVENTORY_NOTE = "Recuento de inventario físico"


def _natural_code_sort_key(code: str) -> tuple[int, int | str, str]:
    """Ordena códigos numéricos por valor entero (200 antes que 1000) y alfanuméricos al final."""
    stripped = code.strip()
    if stripped.isdigit():
        return (0, int(stripped), stripped)
    match = re.match(r"^(\d+)(.*)$", stripped)
    if match:
        return (1, int(match.group(1)), match.group(2).lower())
    return (2, stripped.lower(), stripped.lower())


class LogisticsService:
    """Orquesta Picking consolidado de depósito, Hoja de Ruta y Recuento Físico Masivo."""

    def __init__(
        self,
        category_repo: CategoryRepository,
        product_repo: ProductRepository,
        stock_movement_repo: StockMovementRepository,
        customer_repo: CustomerRepository,
        sale_order_repo: SaleOrderRepository,
        credit_note_repo: CreditNoteRepository | None = None,
        cash_movement_repo: CashMovementRepository | None = None,
    ) -> None:
        self._category_repo = category_repo
        self._product_repo = product_repo
        self._stock_movement_repo = stock_movement_repo
        self._customer_repo = customer_repo
        self._sale_order_repo = sale_order_repo
        self._credit_note_repo = credit_note_repo
        self._cash_movement_repo = cash_movement_repo

    def build_picking_sheet(
        self, dto: BuildLogisticsSheetRequestDto
    ) -> PickingSheetResponseDto:
        """Consolida líneas de N pedidos de venta agrupadas y ordenadas para armar en depósito."""
        orders = self._load_valid_sale_orders(dto.sale_order_ids)
        customers_by_id = {c.id: c for c in self._customer_repo.list_all()}
        categories_by_id = {c.id: c.name for c in self._category_repo.list_all()}

        needed_product_ids = list(
            {
                line.product_id
                for order in orders
                for line in order.lines
                if not line.is_promo_line and line.product_id is not None
            }
        )
        products_by_id = {
            p.id: p for p in self._product_repo.get_many_by_ids(needed_product_ids)
        }

        consolidated: dict[UUID, dict[str, object]] = {}
        for order in orders:
            customer = customers_by_id.get(order.customer_id)
            customer_name = customer.name if customer else "Cliente eliminado"
            is_pending_delivery = order.delivery_status in (
                OrderDeliveryStatus.DRAFT,
                OrderDeliveryStatus.CONFIRMED,
            )

            for line in order.lines:
                if line.is_promo_line or line.product_id is None:
                    continue
                product = products_by_id.get(line.product_id)
                if product is None:
                    raise NotFoundError(
                        f"El producto '{line.product_id}' referenciado en el pedido "
                        f"'{order.order_number}' no existe."
                    )

                bucket = consolidated.get(product.id)
                if bucket is None:
                    cat_name = (
                        categories_by_id.get(product.category_id, UNCATEGORIZED_LABEL)
                        if product.category_id
                        else UNCATEGORIZED_LABEL
                    )
                    bucket = {
                        "product": product,
                        "category_name": cat_name,
                        "total_quantity": 0,
                        "pending_deduction_quantity": 0,
                        "allocations_by_order": {},
                    }
                    consolidated[product.id] = bucket

                bucket["total_quantity"] = int(bucket["total_quantity"]) + line.quantity
                if is_pending_delivery:
                    bucket["pending_deduction_quantity"] = (
                        int(bucket["pending_deduction_quantity"]) + line.quantity
                    )

                alloc_map: dict[UUID, PickingOrderAllocationDto] = bucket[  # type: ignore[assignment]
                    "allocations_by_order"
                ]
                existing_alloc = alloc_map.get(order.id)
                if existing_alloc is None:
                    alloc_map[order.id] = PickingOrderAllocationDto(
                        order_id=order.id,
                        order_number=order.order_number,
                        customer_name=customer_name,
                        quantity=line.quantity,
                        delivery_status=order.delivery_status,
                    )
                else:
                    alloc_map[order.id] = PickingOrderAllocationDto(
                        order_id=order.id,
                        order_number=order.order_number,
                        customer_name=customer_name,
                        quantity=existing_alloc.quantity + line.quantity,
                        delivery_status=order.delivery_status,
                    )

        items: list[PickingSheetItemDto] = []
        for raw in consolidated.values():
            prod: Product = raw["product"]  # type: ignore[assignment]
            cat_label = str(raw["category_name"])
            total_qty = int(raw["total_quantity"])
            pending_qty = int(raw["pending_deduction_quantity"])
            projected_remaining = prod.current_stock - pending_qty
            available_positive = max(0, prod.current_stock)
            shortage_qty = max(0, pending_qty - available_positive)
            has_shortage = shortage_qty > 0
            allocs = sorted(
                raw["allocations_by_order"].values(),  # type: ignore[attr-defined]
                key=lambda a: a.order_number,
            )
            items.append(
                PickingSheetItemDto(
                    product_id=prod.id,
                    product_code=prod.code,
                    product_name=prod.name,
                    category_name=cat_label,
                    total_quantity=total_qty,
                    pending_deduction_quantity=pending_qty,
                    current_stock=prod.current_stock,
                    projected_remaining_stock=projected_remaining,
                    has_stock_shortage=has_shortage,
                    shortage_quantity=shortage_qty,
                    allocations=allocs,
                )
            )

        items.sort(
            key=lambda item: (
                1 if item.category_name == UNCATEGORIZED_LABEL else 0,
                item.category_name.lower(),
                _natural_code_sort_key(item.product_code),
                item.product_name.lower(),
            )
        )

        total_units = sum(item.total_quantity for item in items)
        shortage_count = sum(1 for item in items if item.has_stock_shortage)
        order_numbers = sorted(o.order_number for o in orders)

        return PickingSheetResponseDto(
            generated_at=datetime.now(UTC),
            orders_count=len(orders),
            distinct_products_count=len(items),
            total_units=total_units,
            shortage_products_count=shortage_count,
            order_numbers=order_numbers,
            items=items,
        )

    def build_route_sheet(
        self, dto: BuildLogisticsSheetRequestDto
    ) -> RouteSheetResponseDto:
        """Construye la Hoja de Ruta agrupada por Ciudad con montos a cobrar y Cta. Cte."""
        orders = self._load_valid_sale_orders(dto.sale_order_ids)
        customers_by_id: dict[UUID, Customer] = {
            c.id: c for c in self._customer_repo.list_all()
        }
        needed_product_ids = list(
            {
                line.product_id
                for order in orders
                for line in order.lines
                if not line.is_promo_line and line.product_id is not None
            }
        )
        products_by_id = {
            p.id: p for p in self._product_repo.get_many_by_ids(needed_product_ids)
        }
        account_balances = self._compute_customer_net_balances()

        stops_by_city: dict[str, list[RouteStopDto]] = {}
        undelivered_ids: list[UUID] = []

        for order in orders:
            if order.delivery_status in (
                OrderDeliveryStatus.DRAFT,
                OrderDeliveryStatus.CONFIRMED,
            ):
                undelivered_ids.append(order.id)

            customer = customers_by_id.get(order.customer_id)
            customer_name = customer.name if customer else "Cliente eliminado"
            city_label = (
                customer.city.strip()
                if customer and customer.city and customer.city.strip()
                else UNSPECIFIED_CITY_LABEL
            )
            total_units = sum(
                line.quantity for line in order.lines if not line.is_promo_line
            )
            amount_to_collect = order.remaining_amount
            total_acct_balance = account_balances.get(
                order.customer_id, amount_to_collect
            )
            prev_balance = quantize_money(total_acct_balance - amount_to_collect)

            previews: list[RouteStopItemPreviewDto] = []
            for line in order.lines:
                if line.is_promo_line or line.product_id is None:
                    continue
                prod = products_by_id.get(line.product_id)
                previews.append(
                    RouteStopItemPreviewDto(
                        product_code=prod.code if prod else "S/C",
                        product_name=prod.name if prod else "Producto",
                        quantity=line.quantity,
                    )
                )

            stop = RouteStopDto(
                order_id=order.id,
                order_number=order.order_number,
                created_at=order.created_at,
                delivery_status=order.delivery_status,
                payment_status=order.payment_status,
                customer_id=order.customer_id,
                customer_name=customer_name,
                city=city_label,
                address=customer.address if customer else None,
                phone=customer.phone if customer else None,
                notes=order.notes,
                lines_count=len(order.lines),
                total_units=total_units,
                order_total=order.total_amount,
                paid_amount=order.paid_amount,
                amount_to_collect=amount_to_collect,
                customer_previous_balance=prev_balance,
                customer_total_account_balance=total_acct_balance,
                lines_preview=previews,
            )
            stops_by_city.setdefault(city_label, []).append(stop)

        city_groups: list[RouteCityGroupDto] = []
        for city_name, city_stops in sorted(
            stops_by_city.items(),
            key=lambda pair: (
                1 if pair[0] == UNSPECIFIED_CITY_LABEL else 0,
                pair[0].lower(),
            ),
        ):
            ordered_stops = sorted(
                city_stops,
                key=lambda s: (s.customer_name.lower(), s.order_number),
            )
            group_units = sum(s.total_units for s in ordered_stops)
            group_order_amount = quantize_money(
                sum((s.order_total for s in ordered_stops), Decimal("0.00"))
            )
            group_to_collect = quantize_money(
                sum((s.amount_to_collect for s in ordered_stops), Decimal("0.00"))
            )
            city_groups.append(
                RouteCityGroupDto(
                    city=city_name,
                    stops_count=len(ordered_stops),
                    total_units=group_units,
                    total_order_amount=group_order_amount,
                    total_to_collect=group_to_collect,
                    stops=ordered_stops,
                )
            )

        total_units_all = sum(g.total_units for g in city_groups)
        total_amount_all = quantize_money(
            sum((g.total_order_amount for g in city_groups), Decimal("0.00"))
        )
        total_collect_all = quantize_money(
            sum((g.total_to_collect for g in city_groups), Decimal("0.00"))
        )

        return RouteSheetResponseDto(
            generated_at=datetime.now(UTC),
            orders_count=len(orders),
            cities_count=len(city_groups),
            total_units=total_units_all,
            total_order_amount=total_amount_all,
            total_to_collect=total_collect_all,
            undelivered_order_ids=undelivered_ids,
            city_groups=city_groups,
        )

    def apply_physical_inventory(
        self,
        dto: ApplyPhysicalInventoryRequestDto,
        actor_id: UUID,
    ) -> ApplyPhysicalInventoryResponseDto:
        """Aplica atómicamente un recuento físico masivo registrando diferencias en el Kardex."""
        seen_ids: set[UUID] = set()
        ordered_product_ids: list[UUID] = []
        for item in dto.items:
            if item.product_id in seen_ids:
                raise BusinessRuleViolationError(
                    "El recuento físico contiene productos duplicados en la misma solicitud."
                )
            seen_ids.add(item.product_id)
            ordered_product_ids.append(item.product_id)

        products_by_id = {
            p.id: p for p in self._product_repo.get_many_by_ids(ordered_product_ids)
        }
        missing = [pid for pid in ordered_product_ids if pid not in products_by_id]
        if missing:
            raise NotFoundError(
                f"No se encontró el producto '{missing[0]}' incluido en el recuento físico."
            )

        clean_notes = (
            dto.notes.strip() if dto.notes and dto.notes.strip() else DEFAULT_INVENTORY_NOTE
        )

        adjustments: list[PhysicalInventoryAppliedItemDto] = []
        unchanged_count = 0

        for item in dto.items:
            product = products_by_id[item.product_id]
            previous_stock = product.current_stock
            delta = item.counted_stock - previous_stock
            if delta == 0:
                unchanged_count += 1
                continue

            resulting_stock = product.apply_stock_delta(delta)
            self._product_repo.save(product, commit=False)

            movement_note = (
                f"{clean_notes} (Sistema: {previous_stock} -> Contado: {resulting_stock})"
            )
            movement = StockMovement(
                product_id=product.id,
                movement_type=StockMovementType.MANUAL_ADJUSTMENT,
                quantity_delta=delta,
                resulting_stock=resulting_stock,
                created_by_id=actor_id,
                notes=movement_note,
            )
            self._stock_movement_repo.save(movement, commit=False)

            valuation_impact = quantize_money(
                product.cost_price_1 * Decimal(delta)
            )
            adjustments.append(
                PhysicalInventoryAppliedItemDto(
                    product_id=product.id,
                    product_code=product.code,
                    product_name=product.name,
                    previous_stock=previous_stock,
                    counted_stock=resulting_stock,
                    quantity_delta=delta,
                    unit_cost=product.cost_price_1,
                    valuation_impact=valuation_impact,
                )
            )

        if adjustments:
            self._product_repo.commit()

        net_units_delta = sum(adj.quantity_delta for adj in adjustments)
        net_valuation_impact = quantize_money(
            sum((adj.valuation_impact for adj in adjustments), Decimal("0.00"))
        )

        return ApplyPhysicalInventoryResponseDto(
            applied_at=datetime.now(UTC),
            submitted_count=len(dto.items),
            adjusted_count=len(adjustments),
            unchanged_count=unchanged_count,
            net_units_delta=net_units_delta,
            net_valuation_impact=net_valuation_impact,
            notes=clean_notes,
            adjustments=adjustments,
        )

    def _load_valid_sale_orders(self, order_ids: list[UUID]) -> list[SaleOrder]:
        seen: set[UUID] = set()
        orders: list[SaleOrder] = []
        for oid in order_ids:
            if oid in seen:
                continue
            seen.add(oid)
            order = self._sale_order_repo.get_by_id(oid)
            if order is None:
                raise NotFoundError(f"El pedido de venta '{oid}' no existe.")
            if order.delivery_status == OrderDeliveryStatus.CANCELLED:
                raise BusinessRuleViolationError(
                    f"El pedido '{order.order_number}' está cancelado y no puede "
                    "incluirse en planillas de logística."
                )
            orders.append(order)
        return orders

    def _compute_customer_net_balances(self) -> dict[UUID, Decimal]:
        all_sales = [
            o
            for o in self._sale_order_repo.list_all()
            if o.delivery_status != OrderDeliveryStatus.CANCELLED
        ]
        debt_by_customer: dict[UUID, Decimal] = {}
        for sale in all_sales:
            prev = debt_by_customer.get(sale.customer_id, Decimal("0.00"))
            debt_by_customer[sale.customer_id] = quantize_money(
                prev + sale.remaining_amount
            )

        credit_by_customer: dict[UUID, Decimal] = {}
        if self._credit_note_repo is not None:
            for cn in self._credit_note_repo.list_all():
                if cn.customer_id is not None:
                    prev = credit_by_customer.get(cn.customer_id, Decimal("0.00"))
                    credit_by_customer[cn.customer_id] = quantize_money(
                        prev + cn.unapplied_credit_amount
                    )

        if self._cash_movement_repo is not None:
            for mov in self._cash_movement_repo.list_all():
                if (
                    mov.sale_order_id is None
                    and mov.customer_id is not None
                    and mov.movement_type == CashMovementType.CUSTOMER_PAYMENT
                ):
                    prev = credit_by_customer.get(mov.customer_id, Decimal("0.00"))
                    credit_by_customer[mov.customer_id] = quantize_money(
                        prev + mov.amount
                    )

        all_customer_ids = set(debt_by_customer.keys()) | set(credit_by_customer.keys())
        return {
            cid: quantize_money(
                debt_by_customer.get(cid, Decimal("0.00"))
                - credit_by_customer.get(cid, Decimal("0.00"))
            )
            for cid in all_customer_ids
        }
