"""Casos de uso de Clientes, Pedidos de Venta, acciones masivas y Cuenta Corriente (#15)."""

import base64
import binascii
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from app.application.dtos.sales_dto import (
    BatchDeleteOrdersResultDto,
    BatchSaleOperationResultDto,
    BatchSaleOrderIdsDto,
    BatchSalePaymentDto,
    CreateCustomerDto,
    CreateSaleOrderDto,
    CustomerResponseDto,
    ImportPartiesFileDto,
    ImportPartiesResultDto,
    RegisterSalePaymentDto,
    SaleOrderResponseDto,
    UpdateCustomerDto,
    UpdateSaleOrderDto,
)
from app.application.interfaces.arca_gateway import ArcaGateway
from app.application.interfaces.cash_repository import (
    CashAccountRepository,
    CashMovementRepository,
)
from app.application.interfaces.catalog_repository import (
    ProductRepository,
    StockMovementRepository,
)
from app.application.interfaces.commercial_repository import PriceListRepository
from app.application.interfaces.fiscal_repository import FiscalProfileRepository
from app.application.interfaces.sales_repository import (
    CustomerRepository,
    SaleOrderRepository,
)
from app.application.interfaces.settings_repository import SystemSettingsRepository
from app.application.services.party_tabular_io import parse_party_table
from app.application.services.product_tabular_io import write_csv_bytes, write_xlsx_bytes
from app.domain.entities.cash import CashMovement
from app.domain.entities.catalog import Product, StockMovement, quantize_money
from app.domain.entities.fiscal import FiscalProfile
from app.domain.entities.promotions import ARGENTINA_TZ
from app.domain.entities.sales import Customer, SaleOrder, SaleOrderLine
from app.domain.enums import (
    ArcaEnvironment,
    ArgentineInvoiceType,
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


def _matches_sale_search(
    order: SaleOrder,
    customer_name: str,
    products_info: dict[UUID, tuple[str, str]],
    term: str,
) -> bool:
    needle = term.lower()
    if needle in order.order_number.lower() or needle in customer_name.lower():
        return True
    if order.notes and needle in order.notes.lower():
        return True
    for line in order.lines:
        if line.is_promo_line and line.description and needle in line.description.lower():
            return True
        if line.product_id is not None:
            code, name = products_info.get(line.product_id, ("", ""))
            if needle in code.lower() or needle in name.lower():
                return True
    return False


class SalesService:
    """Orquesta Clientes, Pedidos de Venta, acciones masivas, entregas (-Stock) y cobros."""

    def __init__(
        self,
        customer_repo: CustomerRepository,
        order_repo: SaleOrderRepository,
        product_repo: ProductRepository,
        stock_movement_repo: StockMovementRepository,
        cash_account_repo: CashAccountRepository,
        cash_movement_repo: CashMovementRepository,
        fiscal_repo: FiscalProfileRepository | None = None,
        arca_gateway: ArcaGateway | None = None,
        settings_repo: SystemSettingsRepository | None = None,
        price_list_repo: PriceListRepository | None = None,
    ) -> None:
        self._customer_repo = customer_repo
        self._order_repo = order_repo
        self._product_repo = product_repo
        self._stock_movement_repo = stock_movement_repo
        self._cash_account_repo = cash_account_repo
        self._cash_movement_repo = cash_movement_repo
        self._fiscal_repo = fiscal_repo
        self._arca_gateway = arca_gateway
        self._settings_repo = settings_repo
        self._price_list_repo = price_list_repo

    def _resolve_price_list_name(self, price_list_id: UUID | None) -> str | None:
        if price_list_id is None or self._price_list_repo is None:
            return None
        pl = self._price_list_repo.get_by_id(price_list_id)
        if pl is None:
            raise NotFoundError("La lista de precios seleccionada no existe.")
        return pl.name

    def create_customer(self, dto: CreateCustomerDto) -> CustomerResponseDto:
        clean_name = dto.name.strip()
        if self._customer_repo.get_by_name(clean_name) is not None:
            raise DuplicateEntityError(f"Ya existe un cliente llamado '{clean_name}'.")
        pl_name = self._resolve_price_list_name(dto.price_list_id)
        saved = self._customer_repo.save(
            Customer(
                name=clean_name,
                city=dto.city,
                address=dto.address,
                phone=dto.phone,
                email=dto.email,
                tax_id=dto.tax_id,
                tax_condition=dto.tax_condition,
                price_list_id=dto.price_list_id,
            )
        )
        return CustomerResponseDto.from_entity(
            saved,
            pending_balance=Decimal("0.00"),
            price_list_name=pl_name,
        )

    def update_customer(
        self, customer_id: UUID, dto: UpdateCustomerDto
    ) -> CustomerResponseDto:
        customer = self._require_customer(customer_id)
        clean_name = dto.name.strip()
        by_name = self._customer_repo.get_by_name(clean_name)
        if by_name is not None and by_name.id != customer.id:
            raise DuplicateEntityError(f"Ya existe otro cliente llamado '{clean_name}'.")
        pl_name = self._resolve_price_list_name(dto.price_list_id)

        customer.update_details(
            name=clean_name,
            city=dto.city,
            address=dto.address,
            phone=dto.phone,
            email=dto.email,
            tax_id=dto.tax_id,
            tax_condition=dto.tax_condition,
            price_list_id=dto.price_list_id,
        )
        saved = self._customer_repo.save(customer)
        balance = self._calculate_customer_pending_balance(saved.id)
        return CustomerResponseDto.from_entity(
            saved,
            pending_balance=balance,
            price_list_name=pl_name,
        )

    def delete_customer(self, customer_id: UUID) -> None:
        """Elimina un cliente si no tiene pedidos activos, cobrados o autorizados en ARCA."""
        customer = self._require_customer(customer_id)
        if self._customer_repo.has_active_orders(customer.id):
            raise BusinessRuleViolationError(
                f"No se puede eliminar al cliente '{customer.name}' "
                "porque tiene pedidos de venta registrados."
            )
        self._customer_repo.delete(customer.id)

    def list_customers(self) -> list[CustomerResponseDto]:
        all_orders = self._order_repo.list_all()
        balances: dict[UUID, Decimal] = {}
        for order in all_orders:
            if order.delivery_status != OrderDeliveryStatus.CANCELLED:
                prev = balances.get(order.customer_id, Decimal("0.00"))
                balances[order.customer_id] = quantize_money(prev + order.remaining_amount)

        pl_names: dict[UUID, str] = (
            {pl.id: pl.name for pl in self._price_list_repo.list_all()}
            if self._price_list_repo is not None
            else {}
        )

        return [
            CustomerResponseDto.from_entity(
                c,
                pending_balance=balances.get(c.id, Decimal("0.00")),
                price_list_name=pl_names.get(c.price_list_id) if c.price_list_id else None,
            )
            for c in self._customer_repo.list_all()
        ]

    def export_customers(
        self, export_format: Literal["xlsx", "csv"] = "xlsx"
    ) -> tuple[bytes, str, str]:
        """Exporta el padrón completo de clientes y sus saldos en Cuenta Corriente."""
        customers_dtos = self.list_customers()
        headers = [
            "Nombre",
            "CUIT/CUIL/DNI",
            "Condición IVA",
            "Ciudad",
            "Dirección",
            "Teléfono",
            "Email",
            "Saldo Deudor (Cta. Cte.)",
            "Fecha de Alta",
        ]
        rows: list[list[str | int | Decimal]] = [
            [
                c.name,
                c.tax_id or "",
                c.tax_condition.value if c.tax_condition else "",
                c.city or "",
                c.address or "",
                c.phone or "",
                c.email or "",
                c.pending_balance,
                c.created_at.strftime("%Y-%m-%d"),
            ]
            for c in customers_dtos
        ]
        if export_format == "csv":
            return (
                write_csv_bytes(headers, rows),
                "text/csv; charset=utf-8",
                "clientes_districloud.csv",
            )
        return (
            write_xlsx_bytes(headers, rows, sheet_name="Clientes"),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "clientes_districloud.xlsx",
        )

    def import_customers(self, dto: ImportPartiesFileDto) -> ImportPartiesResultDto:
        """Importa clientes desde Excel (.xlsx) o CSV (.csv) de Odoo o planilla propia."""
        try:
            raw_bytes = base64.b64decode(dto.content_base64, validate=False)
        except (binascii.Error, ValueError) as exc:
            raise BusinessRuleViolationError(
                "El contenido del archivo de clientes no es un Base64 válido."
            ) from exc

        rows, warnings = parse_party_table(dto.filename, raw_bytes, entity_label="clientes")
        existing_all = self._customer_repo.list_all()
        by_name = {c.name.lower(): c for c in existing_all}
        by_tax = {c.tax_id: c for c in existing_all if c.tax_id}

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
                    name=new_name,
                    city=row.city if row.city is not None else target.city,
                    address=row.address if row.address is not None else target.address,
                    phone=row.phone if row.phone is not None else target.phone,
                    email=row.email if row.email is not None else target.email,
                    tax_id=row.tax_id if row.tax_id is not None else target.tax_id,
                    tax_condition=(
                        row.tax_condition
                        if row.tax_condition is not None
                        else target.tax_condition
                    ),
                )
                saved = self._customer_repo.save(target)
                by_name.pop(old_key, None)
                by_name[saved.name.lower()] = saved
                if saved.tax_id:
                    by_tax[saved.tax_id] = saved
                updated += 1
            else:
                if row.name.lower() in by_name:
                    skipped += 1
                    continue
                saved = self._customer_repo.save(
                    Customer(
                        name=row.name,
                        city=row.city,
                        address=row.address,
                        phone=row.phone,
                        email=row.email,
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

    def create_sale_order(
        self, dto: CreateSaleOrderDto, actor_id: UUID
    ) -> SaleOrderResponseDto:
        if dto.initial_status not in (
            OrderDeliveryStatus.DRAFT,
            OrderDeliveryStatus.CONFIRMED,
        ):
            raise BusinessRuleViolationError(
                "Un nuevo pedido de venta solo puede iniciar en estado Presupuesto o Confirmado."
            )
        customer = self._require_customer(dto.customer_id)

        products_info: dict[UUID, tuple[str, str]] = {}
        order_lines: list[SaleOrderLine] = []

        for line_dto in dto.lines:
            if line_dto.is_promo_line:
                order_lines.append(
                    SaleOrderLine(
                        product_id=None,
                        quantity=line_dto.quantity,
                        unit_price=line_dto.unit_price,
                        description=line_dto.description,
                        is_promo_line=True,
                    )
                )
                continue
            if line_dto.product_id is None:
                raise BusinessRuleViolationError(
                    "Cada línea de producto debe indicar un producto válido."
                )
            product = self._require_product(line_dto.product_id)
            products_info[product.id] = (product.code, product.name)
            order_lines.append(
                SaleOrderLine(
                    product_id=product.id,
                    quantity=line_dto.quantity,
                    unit_price=line_dto.unit_price,
                    discount_percent=line_dto.discount_percent,
                    unit_cost_snapshot=product.cost_price_1,
                    vat_rate=product.vat_rate,
                    description=line_dto.description,
                )
            )

        invoice_type = self._resolve_sale_invoice_type(
            customer=customer, force_x=dto.force_comprobante_x
        )
        prefix = self._get_sale_prefix()

        order = SaleOrder(
            customer_id=customer.id,
            lines=order_lines,
            created_by_id=actor_id,
            order_number=self._order_repo.next_order_number(prefix=prefix),
            invoice_type=invoice_type,
            delivery_status=dto.initial_status,
            global_discount_percent=dto.global_discount_percent,
            global_discount_amount=dto.global_discount_amount,
            notes=dto.notes,
        )
        saved = self._order_repo.save(order, commit=True)
        return SaleOrderResponseDto.from_entity(
            saved,
            customer_name=customer.name,
            products_info=products_info,
            customer_tax_id=customer.tax_id,
            customer_tax_condition=customer.tax_condition,
        )

    def update_sale_order(
        self, order_id: UUID, dto: UpdateSaleOrderDto
    ) -> SaleOrderResponseDto:
        """Actualiza cliente, líneas y descuentos de un pedido aún no entregado ni con CAE."""
        order = self._require_order(order_id)
        customer = self._require_customer(dto.customer_id)

        products_info: dict[UUID, tuple[str, str]] = {}
        order_lines: list[SaleOrderLine] = []
        for line_dto in dto.lines:
            if line_dto.is_promo_line:
                order_lines.append(
                    SaleOrderLine(
                        product_id=None,
                        quantity=line_dto.quantity,
                        unit_price=line_dto.unit_price,
                        description=line_dto.description,
                        is_promo_line=True,
                    )
                )
                continue
            if line_dto.product_id is None:
                raise BusinessRuleViolationError(
                    "Cada línea de producto debe indicar un producto válido."
                )
            product = self._require_product(line_dto.product_id)
            products_info[product.id] = (product.code, product.name)
            order_lines.append(
                SaleOrderLine(
                    product_id=product.id,
                    quantity=line_dto.quantity,
                    unit_price=line_dto.unit_price,
                    discount_percent=line_dto.discount_percent,
                    unit_cost_snapshot=product.cost_price_1,
                    vat_rate=product.vat_rate,
                    description=line_dto.description,
                )
            )

        invoice_type = self._resolve_sale_invoice_type(
            customer=customer, force_x=dto.force_comprobante_x
        )
        order.update_details(
            customer_id=customer.id,
            lines=order_lines,
            invoice_type=invoice_type,
            global_discount_percent=dto.global_discount_percent,
            global_discount_amount=dto.global_discount_amount,
            notes=dto.notes,
        )
        saved = self._order_repo.save(order, commit=True)
        return SaleOrderResponseDto.from_entity(
            saved,
            customer_name=customer.name,
            products_info=products_info,
            customer_tax_id=customer.tax_id,
            customer_tax_condition=customer.tax_condition,
            fiscal_profile=self._get_current_fiscal_profile(),
        )

    def confirm_order(self, order_id: UUID) -> SaleOrderResponseDto:
        """Confirma un pedido de venta (DRAFT -> CONFIRMED) sin descontar aún Stock."""
        order = self._require_order(order_id)
        customer = self._require_customer(order.customer_id)
        order.confirm()
        saved = self._order_repo.save(order, commit=True)
        return self._to_response_dto(saved, customer=customer)

    def mark_order_delivered(
        self, order_id: UUID, actor_id: UUID
    ) -> SaleOrderResponseDto:
        """Descuenta unidades del Stock + Kardex y marca el pedido como DELIVERED (ACID)."""
        order = self._require_order(order_id)
        customer = self._require_customer(order.customer_id)

        order.mark_delivered()
        products_info: dict[UUID, tuple[str, str]] = {}
        allow_negative = self._allow_negative_stock()

        loaded_products: dict[UUID, Product] = {}
        for line in order.lines:
            if line.is_promo_line or line.product_id is None:
                continue
            product = loaded_products.get(line.product_id) or self._require_product(
                line.product_id
            )
            loaded_products[product.id] = product
            if not allow_negative and product.current_stock - line.quantity < 0:
                raise BusinessRuleViolationError(
                    f"Stock insuficiente para '{product.name}' "
                    f"(disponible: {product.current_stock}, solicitado: {line.quantity})."
                )
            resulting_stock = product.apply_stock_delta(-line.quantity)
            self._product_repo.save(product, commit=False)
            self._stock_movement_repo.save(
                StockMovement(
                    product_id=product.id,
                    movement_type=StockMovementType.SALE_DELIVERY,
                    quantity_delta=-line.quantity,
                    resulting_stock=resulting_stock,
                    created_by_id=actor_id,
                    notes=f"Entrega {order.order_number} ({customer.name})",
                ),
                commit=False,
            )
            products_info[product.id] = (product.code, product.name)

        saved_order = self._order_repo.save(order, commit=True)
        return SaleOrderResponseDto.from_entity(
            saved_order,
            customer_name=customer.name,
            products_info=products_info,
            customer_tax_id=customer.tax_id,
            customer_tax_condition=customer.tax_condition,
        )

    def cancel_order(self, order_id: UUID) -> SaleOrderResponseDto:
        order = self._require_order(order_id)
        customer = self._require_customer(order.customer_id)
        order.cancel()
        saved = self._order_repo.save(order, commit=True)
        return self._to_response_dto(saved, customer=customer)

    def delete_order(self, order_id: UUID) -> None:
        """Elimina físicamente un pedido de venta sin revertir el stock ni saldos de caja."""
        order = self._require_order(order_id)
        if self._has_protected_real_cae(order):
            raise BusinessRuleViolationError(
                f"El comprobante {order.order_number} tiene CAE oficial en ARCA "
                "y no puede eliminarse."
            )
        self._order_repo.delete(order.id, commit=True)

    def batch_delete_orders(
        self, dto: BatchSaleOrderIdsDto
    ) -> BatchDeleteOrdersResultDto:
        """Elimina en lote pedidos seleccionados sin devolver stock."""
        unique_ids = list(dict.fromkeys(dto.order_ids))
        orders = [self._require_order(oid) for oid in unique_ids]
        deleted_count = 0
        skipped: list[str] = []

        for order in orders:
            if self._has_protected_real_cae(order):
                skipped.append(f"{order.order_number} (con CAE oficial)")
                continue
            self._order_repo.delete(order.id, commit=False)
            deleted_count += 1

        if deleted_count > 0:
            self._order_repo.commit()

        return BatchDeleteOrdersResultDto(
            deleted_count=deleted_count,
            skipped=skipped,
        )

    def register_order_payment(
        self,
        order_id: UUID,
        dto: RegisterSalePaymentDto,
        actor_id: UUID,
    ) -> SaleOrderResponseDto:
        """Registra cobro parcial o total ingresando dinero en la cuenta de Caja elegida (ACID)."""
        order = self._require_order(order_id)
        customer = self._require_customer(order.customer_id)
        account = self._cash_account_repo.get_by_id(dto.cash_account_id)
        if account is None:
            raise NotFoundError("La caja o cuenta seleccionada no existe.")
        if not account.is_active:
            raise BusinessRuleViolationError(
                f"La cuenta '{account.name}' está archivada/inactiva y no admite nuevos cobros."
            )

        order.register_payment(dto.amount)
        resulting_balance = account.credit(dto.amount)

        self._cash_account_repo.save(account, commit=False)
        clean_desc = dto.description.strip() if dto.description else ""
        note_detail = f" - {clean_desc}" if clean_desc else ""
        self._cash_movement_repo.save(
            CashMovement(
                cash_account_id=account.id,
                movement_type=CashMovementType.CUSTOMER_PAYMENT,
                amount=dto.amount,
                resulting_balance=resulting_balance,
                created_by_id=actor_id,
                sale_order_id=order.id,
                description=f"Cobro {order.order_number} a {customer.name}{note_detail}",
            ),
            commit=False,
        )
        saved_order = self._order_repo.save(order, commit=True)
        return self._to_response_dto(saved_order, customer=customer)

    def batch_confirm_orders(
        self, dto: BatchSaleOrderIdsDto
    ) -> BatchSaleOperationResultDto:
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
        updated_by_id: dict[UUID, SaleOrder] = {o.id: o for o in orders}
        for idx, order in enumerate(to_confirm):
            order.confirm()
            is_last = idx == len(to_confirm) - 1
            updated_by_id[order.id] = self._order_repo.save(order, commit=is_last)

        customers_map = {c.id: c.name for c in self._customer_repo.list_all()}
        products_info = {p.id: (p.code, p.name) for p in self._product_repo.list_all()}
        return BatchSaleOperationResultDto(
            processed_count=len(to_confirm),
            orders=[
                SaleOrderResponseDto.from_entity(
                    updated_by_id[oid],
                    customer_name=customers_map.get(
                        updated_by_id[oid].customer_id, "Cliente"
                    ),
                    products_info=products_info,
                )
                for oid in unique_ids
            ],
        )

    def batch_deliver_orders(
        self, dto: BatchSaleOrderIdsDto, actor_id: UUID
    ) -> BatchSaleOperationResultDto:
        """Marca como ENTREGADOS los pedidos seleccionados (-Stock + Kardex sin duplicar)."""
        unique_ids = list(dict.fromkeys(dto.order_ids))
        orders = [self._require_order(oid) for oid in unique_ids]
        for order in orders:
            if order.delivery_status == OrderDeliveryStatus.CANCELLED:
                raise BusinessRuleViolationError(
                    f"El pedido {order.order_number} está cancelado y no puede entregarse."
                )

        customers_map = {c.id: c.name for c in self._customer_repo.list_all()}
        to_deliver = [
            o for o in orders if o.delivery_status != OrderDeliveryStatus.DELIVERED
        ]
        loaded_products: dict[UUID, Product] = {}
        updated_by_id: dict[UUID, SaleOrder] = {o.id: o for o in orders}
        allow_negative = self._allow_negative_stock()

        for idx, order in enumerate(to_deliver):
            cust_name = customers_map.get(order.customer_id, "Cliente")
            order.mark_delivered()
            for line in order.lines:
                if line.is_promo_line or line.product_id is None:
                    continue
                product = loaded_products.get(line.product_id) or self._require_product(
                    line.product_id
                )
                loaded_products[product.id] = product
                if not allow_negative and product.current_stock - line.quantity < 0:
                    raise BusinessRuleViolationError(
                        f"Stock insuficiente para '{product.name}' en {order.order_number} "
                        f"(disponible: {product.current_stock}, solicitado: {line.quantity})."
                    )
                resulting_stock = product.apply_stock_delta(-line.quantity)
                self._product_repo.save(product, commit=False)
                self._stock_movement_repo.save(
                    StockMovement(
                        product_id=product.id,
                        movement_type=StockMovementType.SALE_DELIVERY,
                        quantity_delta=-line.quantity,
                        resulting_stock=resulting_stock,
                        created_by_id=actor_id,
                        notes=f"Entrega masiva {order.order_number} ({cust_name})",
                    ),
                    commit=False,
                )
            is_last = idx == len(to_deliver) - 1
            updated_by_id[order.id] = self._order_repo.save(order, commit=is_last)

        products_info = {p.id: (p.code, p.name) for p in self._product_repo.list_all()}
        return BatchSaleOperationResultDto(
            processed_count=len(to_deliver),
            orders=[
                SaleOrderResponseDto.from_entity(
                    updated_by_id[oid],
                    customer_name=customers_map.get(
                        updated_by_id[oid].customer_id, "Cliente"
                    ),
                    products_info=products_info,
                )
                for oid in unique_ids
            ],
        )

    def batch_pay_orders(
        self, dto: BatchSalePaymentDto, actor_id: UUID
    ) -> BatchSaleOperationResultDto:
        """Cobra el saldo pendiente completo de todos los pedidos de venta seleccionados (ACID)."""
        account = self._cash_account_repo.get_by_id(dto.cash_account_id)
        if account is None:
            raise NotFoundError("La caja o cuenta seleccionada no existe.")
        if not account.is_active:
            raise BusinessRuleViolationError(
                f"La cuenta '{account.name}' está archivada/inactiva y no admite nuevos cobros."
            )

        unique_ids = list(dict.fromkeys(dto.order_ids))
        orders = [self._require_order(oid) for oid in unique_ids]
        for order in orders:
            if order.delivery_status == OrderDeliveryStatus.CANCELLED:
                raise BusinessRuleViolationError(
                    f"El pedido {order.order_number} está cancelado y no admite cobros."
                )

        customers_map = {c.id: c.name for c in self._customer_repo.list_all()}
        to_pay = [o for o in orders if o.remaining_amount > Decimal("0.00")]
        clean_desc = dto.description.strip() if dto.description else ""
        note_detail = f" - {clean_desc}" if clean_desc else ""
        updated_by_id: dict[UUID, SaleOrder] = {o.id: o for o in orders}

        if to_pay:
            for order in to_pay:
                amount = order.remaining_amount
                cust_name = customers_map.get(order.customer_id, "Cliente")
                order.register_payment(amount)
                resulting_balance = account.credit(amount)
                self._cash_movement_repo.save(
                    CashMovement(
                        cash_account_id=account.id,
                        movement_type=CashMovementType.CUSTOMER_PAYMENT,
                        amount=amount,
                        resulting_balance=resulting_balance,
                        created_by_id=actor_id,
                        sale_order_id=order.id,
                        description=f"Cobro masivo {order.order_number} a {cust_name}{note_detail}",
                    ),
                    commit=False,
                )
                updated_by_id[order.id] = self._order_repo.save(order, commit=False)
            self._cash_account_repo.save(account, commit=True)

        products_info = {p.id: (p.code, p.name) for p in self._product_repo.list_all()}
        return BatchSaleOperationResultDto(
            processed_count=len(to_pay),
            orders=[
                SaleOrderResponseDto.from_entity(
                    updated_by_id[oid],
                    customer_name=customers_map.get(
                        updated_by_id[oid].customer_id, "Cliente"
                    ),
                    products_info=products_info,
                )
                for oid in unique_ids
            ],
        )

    def get_sale_order(self, order_id: UUID) -> SaleOrderResponseDto:
        order = self._require_order(order_id)
        customer = self._require_customer(order.customer_id)
        return self._to_response_dto(order, customer=customer)

    def authorize_order_in_arca(self, order_id: UUID) -> SaleOrderResponseDto:
        """Solicita CAE ante ARCA (o Simulación) para una Factura A, B o C y genera su QR."""
        if self._fiscal_repo is None or self._arca_gateway is None:
            raise BusinessRuleViolationError(
                "El servicio de autorización electrónica ARCA no está configurado."
            )
        profile = self._fiscal_repo.get_singleton()
        if (
            profile is None
            or not profile.is_fiscal_enabled
            or profile.arca_environment == ArcaEnvironment.DISABLED
        ):
            raise BusinessRuleViolationError(
                "Activá primero Datos Fiscales y elegí el modo ARCA (Simulación, Homologación o Producción)."  # noqa: E501
            )

        order = self._require_order(order_id)
        customer = self._require_customer(order.customer_id)

        # Si el pedido había quedado como X antes de activar Datos Fiscales, actualizar su letra
        if order.invoice_type == ArgentineInvoiceType.COMPROBANTE_X:
            order.invoice_type = ArgentineInvoiceType.resolve(
                is_fiscal_enabled=True,
                issuer_condition=profile.tax_condition,
                receiver_condition=customer.tax_condition,
            )

        token, sign, expires_at = self._arca_gateway.authenticate_wsaa(profile)
        if not profile.has_valid_wsaa_ticket():
            profile.cache_wsaa_ticket(token, sign, expires_at)
            profile = self._fiscal_repo.save(profile)

        next_local_num = self._order_repo.next_fiscal_voucher_number(order.invoice_type)
        cae, cae_due, fiscal_num = self._arca_gateway.authorize_sale_voucher(
            profile=profile,
            order=order,
            customer=customer,
            next_local_number=next_local_num,
        )
        order.record_arca_authorization(
            cae=cae,
            cae_due_date=cae_due,
            fiscal_voucher_number=fiscal_num,
        )
        saved_order = self._order_repo.save(order, commit=True)
        return self._to_response_dto(saved_order, customer=customer)

    def list_sale_orders(
        self,
        customer_id: UUID | None = None,
        delivery_status: OrderDeliveryStatus | None = None,
        exclude_cancelled: bool = True,
        payment_status: PaymentStatus | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        search: str | None = None,
    ) -> list[SaleOrderResponseDto]:
        if start_date is not None and end_date is not None and start_date > end_date:
            raise BusinessRuleViolationError(
                "La fecha 'Desde' no puede ser posterior a la fecha 'Hasta'."
            )
        customers_by_id = {c.id: c for c in self._customer_repo.list_all()}
        products_info = {p.id: (p.code, p.name) for p in self._product_repo.list_all()}
        orders = self._order_repo.list_all(
            customer_id=customer_id,
            delivery_status=delivery_status,
        )

        fiscal_prof = self._get_current_fiscal_profile()
        clean_search = search.strip() if search and search.strip() else None
        filtered: list[SaleOrderResponseDto] = []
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
            cust = customers_by_id.get(order.customer_id)
            cust_name = cust.name if cust is not None else "Cliente"
            if clean_search is not None and not _matches_sale_search(
                order, cust_name, products_info, clean_search
            ):
                continue
            filtered.append(
                SaleOrderResponseDto.from_entity(
                    order,
                    customer_name=cust_name,
                    products_info=products_info,
                    customer_tax_id=cust.tax_id if cust is not None else None,
                    customer_tax_condition=cust.tax_condition if cust is not None else None,
                    fiscal_profile=fiscal_prof,
                )
            )
        return filtered

    def _calculate_customer_pending_balance(self, customer_id: UUID) -> Decimal:
        orders = self._order_repo.list_all(customer_id=customer_id)
        total_pending = sum(
            (
                o.remaining_amount
                for o in orders
                if o.delivery_status != OrderDeliveryStatus.CANCELLED
            ),
            Decimal("0.00"),
        )
        return quantize_money(total_pending)

    def _to_response_dto(
        self, order: SaleOrder, customer: Customer
    ) -> SaleOrderResponseDto:
        products_info: dict[UUID, tuple[str, str]] = {}
        for line in order.lines:
            if line.product_id is None:
                continue
            prod = self._product_repo.get_by_id(line.product_id)
            if prod is not None:
                products_info[prod.id] = (prod.code, prod.name)
        return SaleOrderResponseDto.from_entity(
            order,
            customer_name=customer.name,
            products_info=products_info,
            customer_tax_id=customer.tax_id,
            customer_tax_condition=customer.tax_condition,
            fiscal_profile=self._get_current_fiscal_profile(),
        )

    def _get_current_fiscal_profile(self) -> FiscalProfile | None:
        return self._fiscal_repo.get_singleton() if self._fiscal_repo is not None else None

    def _has_protected_real_cae(self, order: SaleOrder) -> bool:
        if not order.cae:
            return False
        profile = self._get_current_fiscal_profile()
        if profile is None:
            return False
        return profile.arca_environment in (
            ArcaEnvironment.HOMOLOGATION,
            ArcaEnvironment.PRODUCTION,
        )

    def _get_sale_prefix(self) -> str:
        if self._settings_repo is None:
            return "S"
        cfg = self._settings_repo.get_singleton()
        return cfg.sale_order_prefix if cfg is not None else "S"

    def _allow_negative_stock(self) -> bool:
        if self._settings_repo is None:
            return True
        cfg = self._settings_repo.get_singleton()
        return cfg.allow_negative_stock_delivery if cfg is not None else True

    def _resolve_sale_invoice_type(
        self, customer: Customer, force_x: bool
    ) -> ArgentineInvoiceType:
        if force_x or self._fiscal_repo is None:
            return ArgentineInvoiceType.COMPROBANTE_X
        profile = self._fiscal_repo.get_singleton()
        if profile is None or not profile.is_fiscal_enabled:
            return ArgentineInvoiceType.COMPROBANTE_X
        return ArgentineInvoiceType.resolve(
            is_fiscal_enabled=True,
            issuer_condition=profile.tax_condition,
            receiver_condition=customer.tax_condition,
        )

    def _require_customer(self, customer_id: UUID) -> Customer:
        customer = self._customer_repo.get_by_id(customer_id)
        if customer is None:
            raise NotFoundError("El cliente seleccionado no existe.")
        return customer

    def _require_product(self, product_id: UUID) -> Product:
        product = self._product_repo.get_by_id(product_id)
        if product is None:
            raise NotFoundError("Uno de los productos del pedido no existe.")
        return product

    def _require_order(self, order_id: UUID) -> SaleOrder:
        order = self._order_repo.get_by_id(order_id)
        if order is None:
            raise NotFoundError("El pedido de venta solicitado no existe.")
        return order
