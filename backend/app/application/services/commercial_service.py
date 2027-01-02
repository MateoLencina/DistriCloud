"""Servicio de Aplicación para Listas de Precios, Mostrador POS en 1 clic y Agenda (#60)."""

from decimal import Decimal
from uuid import UUID

from app.application.dtos.commercial_dto import (
    AgendaItemResponseDto,
    AgendaOverviewDto,
    CreateAgendaItemDto,
    CreatePriceListDto,
    PosCheckoutRequestDto,
    PosCheckoutResponseDto,
    PriceListResponseDto,
    UpdateAgendaItemDto,
    UpdatePriceListDto,
)
from app.application.dtos.sales_dto import SaleOrderResponseDto
from app.application.interfaces.cash_repository import (
    CashAccountRepository,
    CashMovementRepository,
)
from app.application.interfaces.catalog_repository import (
    ProductRepository,
    StockMovementRepository,
)
from app.application.interfaces.commercial_repository import (
    AgendaItemRepository,
    PriceListRepository,
)
from app.application.interfaces.fiscal_repository import FiscalProfileRepository
from app.application.interfaces.purchase_repository import SupplierRepository
from app.application.interfaces.sales_repository import (
    CustomerRepository,
    SaleOrderRepository,
)
from app.application.interfaces.settings_repository import SystemSettingsRepository
from app.domain.entities.cash import CashMovement
from app.domain.entities.catalog import Product, StockMovement, quantize_money
from app.domain.entities.commercial import AgendaItem, PriceList
from app.domain.entities.fiscal import FiscalProfile
from app.domain.entities.promotions import today_argentina
from app.domain.entities.sales import Customer, SaleOrder, SaleOrderLine
from app.domain.enums import (
    AgendaItemKind,
    AgendaUrgencyStatus,
    ArgentineInvoiceType,
    CashMovementType,
    OrderDeliveryStatus,
    StockMovementType,
    TaxCondition,
)
from app.domain.exceptions import (
    BusinessRuleViolationError,
    DuplicateEntityError,
    NotFoundError,
)

DEFAULT_POS_CUSTOMER_NAME = "Consumidor Final Mostrador"


class CommercialService:
    """Orquesta Listas de Precios, Mostrador Rápido POS (1 clic ACID) y Agenda Operativa."""

    def __init__(
        self,
        price_list_repo: PriceListRepository,
        agenda_repo: AgendaItemRepository,
        customer_repo: CustomerRepository,
        supplier_repo: SupplierRepository,
        sale_order_repo: SaleOrderRepository,
        product_repo: ProductRepository,
        stock_movement_repo: StockMovementRepository,
        cash_account_repo: CashAccountRepository,
        cash_movement_repo: CashMovementRepository,
        fiscal_repo: FiscalProfileRepository | None = None,
        settings_repo: SystemSettingsRepository | None = None,
    ) -> None:
        self._price_list_repo = price_list_repo
        self._agenda_repo = agenda_repo
        self._customer_repo = customer_repo
        self._supplier_repo = supplier_repo
        self._sale_order_repo = sale_order_repo
        self._product_repo = product_repo
        self._stock_movement_repo = stock_movement_repo
        self._cash_account_repo = cash_account_repo
        self._cash_movement_repo = cash_movement_repo
        self._fiscal_repo = fiscal_repo
        self._settings_repo = settings_repo

    # ─────────────────────────────────────────────────────────────────
    # 1. LISTAS DE PRECIOS (PRICELISTS)
    # ─────────────────────────────────────────────────────────────────
    def list_price_lists(self, only_active: bool = False) -> list[PriceListResponseDto]:
        assigned_counts: dict[UUID, int] = {}
        for cust in self._customer_repo.list_all():
            if cust.price_list_id is not None:
                assigned_counts[cust.price_list_id] = (
                    assigned_counts.get(cust.price_list_id, 0) + 1
                )

        lists = self._price_list_repo.list_all()
        if only_active:
            lists = [pl for pl in lists if pl.is_active]

        return [
            PriceListResponseDto.from_entity(
                pl,
                assigned_customers_count=assigned_counts.get(pl.id, 0),
            )
            for pl in lists
        ]

    def create_price_list(self, dto: CreatePriceListDto) -> PriceListResponseDto:
        clean_name = dto.name.strip()
        if self._price_list_repo.get_by_name(clean_name) is not None:
            raise DuplicateEntityError(
                f"Ya existe una lista de precios llamada '{clean_name}'."
            )
        saved = self._price_list_repo.save(
            PriceList(
                name=clean_name,
                adjustment_percent=dto.adjustment_percent,
                round_commercial=dto.round_commercial,
                is_active=dto.is_active,
                notes=dto.notes,
            )
        )
        return PriceListResponseDto.from_entity(saved, assigned_customers_count=0)

    def update_price_list(
        self, price_list_id: UUID, dto: UpdatePriceListDto
    ) -> PriceListResponseDto:
        price_list = self._require_price_list(price_list_id)
        clean_name = dto.name.strip()
        existing = self._price_list_repo.get_by_name(clean_name)
        if existing is not None and existing.id != price_list.id:
            raise DuplicateEntityError(
                f"Ya existe otra lista de precios llamada '{clean_name}'."
            )

        price_list.update_details(
            name=clean_name,
            adjustment_percent=dto.adjustment_percent,
            round_commercial=dto.round_commercial,
            is_active=dto.is_active,
            notes=dto.notes,
        )
        saved = self._price_list_repo.save(price_list)
        count = sum(
            1
            for c in self._customer_repo.list_all()
            if c.price_list_id == saved.id
        )
        return PriceListResponseDto.from_entity(saved, assigned_customers_count=count)

    def delete_price_list(self, price_list_id: UUID) -> None:
        price_list = self._require_price_list(price_list_id)
        self._price_list_repo.delete(price_list.id)

    # ─────────────────────────────────────────────────────────────────
    # 2. MOSTRADOR RÁPIDO / PUNTO DE VENTA EN 1 CLIC (POS)
    # ─────────────────────────────────────────────────────────────────
    def pos_checkout(
        self, dto: PosCheckoutRequestDto, actor_id: UUID
    ) -> PosCheckoutResponseDto:
        """Ejecuta en una única operación: Pedido + Entrega (-Stock/Kardex) + Cobro (+Caja)."""
        customer = self._resolve_or_create_pos_customer(dto.customer_id)
        allow_negative = self._allow_negative_stock()
        prefix = self._get_sale_prefix()

        loaded_products: dict[UUID, Product] = {}
        products_info: dict[UUID, tuple[str, str]] = {}
        order_lines: list[SaleOrderLine] = []

        for line_dto in dto.lines:
            product = loaded_products.get(line_dto.product_id) or self._require_product(
                line_dto.product_id
            )
            loaded_products[product.id] = product
            products_info[product.id] = (product.code, product.name)
            order_lines.append(
                SaleOrderLine(
                    product_id=product.id,
                    quantity=line_dto.quantity,
                    unit_price=line_dto.unit_price,
                    discount_percent=line_dto.discount_percent,
                    unit_cost_snapshot=product.cost_price_1,
                    vat_rate=product.vat_rate,
                )
            )

        fiscal_profile = self._get_fiscal_profile()
        invoice_type = self._resolve_invoice_type(
            customer=customer,
            fiscal_profile=fiscal_profile,
            force_x=dto.force_comprobante_x,
        )

        order = SaleOrder(
            customer_id=customer.id,
            lines=order_lines,
            created_by_id=actor_id,
            order_number=self._sale_order_repo.next_order_number(prefix=prefix),
            invoice_type=invoice_type,
            delivery_status=OrderDeliveryStatus.CONFIRMED,
            global_discount_percent=dto.global_discount_percent,
            global_discount_amount=dto.global_discount_amount,
            notes=dto.notes or "Venta Mostrador POS",
        )
        order.mark_delivered()

        # Determinar monto a cobrar y validar cuenta de Caja antes de persistir cambios
        collected_amount = Decimal("0.00")
        cash_account_name: str | None = None
        account = None

        if dto.cash_account_id is not None:
            account = self._cash_account_repo.get_by_id(dto.cash_account_id)
            if account is None:
                raise NotFoundError("La caja o cuenta seleccionada no existe.")
            if not account.is_active:
                raise BusinessRuleViolationError(
                    f"La cuenta '{account.name}' está inactiva y no admite cobros en Mostrador."
                )
            target_paid = (
                order.total_amount
                if dto.paid_amount is None
                else quantize_money(Decimal(dto.paid_amount))
            )
            if target_paid > order.total_amount:
                raise BusinessRuleViolationError(
                    "El monto a cobrar en caja no puede superar el total del ticket "
                    "(usá 'Efectivo recibido' para calcular el vuelto)."
                )
            collected_amount = target_paid
            cash_account_name = account.name
        elif dto.paid_amount is not None and dto.paid_amount > Decimal("0.00"):
            raise BusinessRuleViolationError(
                "Seleccioná una Caja o Cuenta para acreditar el cobro de Mostrador."
            )

        # Validar disponibilidad de stock acumulada por producto antes de tocar base de datos
        requested_by_product: dict[UUID, int] = {}
        for line in order.lines:
            requested_by_product[line.product_id] = (
                requested_by_product.get(line.product_id, 0) + line.quantity
            )
        if not allow_negative:
            for pid, qty in requested_by_product.items():
                prod = loaded_products[pid]
                if prod.current_stock - qty < 0:
                    raise BusinessRuleViolationError(
                        f"Stock insuficiente para '{prod.name}' "
                        f"(disponible: {prod.current_stock}, solicitado: {qty})."
                    )

        # 1) Descontar Stock y registrar Kardex sin hacer commit todavía
        for line in order.lines:
            prod = loaded_products[line.product_id]
            resulting_stock = prod.apply_stock_delta(-line.quantity)
            self._product_repo.save(prod, commit=False)
            self._stock_movement_repo.save(
                StockMovement(
                    product_id=prod.id,
                    movement_type=StockMovementType.SALE_DELIVERY,
                    quantity_delta=-line.quantity,
                    resulting_stock=resulting_stock,
                    created_by_id=actor_id,
                    notes=f"Mostrador POS {order.order_number} ({customer.name})",
                ),
                commit=False,
            )

        # 2) Persistir el pedido para garantizar FK válida antes de registrar CashMovement
        if collected_amount > Decimal("0.00") and account is not None:
            order.register_payment(collected_amount)
            saved_order = self._sale_order_repo.save(order, commit=False)
            resulting_balance = account.credit(collected_amount)
            self._cash_account_repo.save(account, commit=False)
            self._cash_movement_repo.save(
                CashMovement(
                    cash_account_id=account.id,
                    movement_type=CashMovementType.CUSTOMER_PAYMENT,
                    amount=collected_amount,
                    resulting_balance=resulting_balance,
                    created_by_id=actor_id,
                    sale_order_id=saved_order.id,
                    description=f"Mostrador POS {saved_order.order_number} ({customer.name})",
                ),
                commit=True,
            )
        else:
            saved_order = self._sale_order_repo.save(order, commit=True)

        tendered = (
            quantize_money(Decimal(dto.tendered_amount))
            if dto.tendered_amount is not None
            else collected_amount
        )
        change = (
            quantize_money(tendered - collected_amount)
            if tendered > collected_amount and collected_amount > Decimal("0.00")
            else Decimal("0.00")
        )

        return PosCheckoutResponseDto(
            order=SaleOrderResponseDto.from_entity(
                saved_order,
                customer_name=customer.name,
                products_info=products_info,
                customer_tax_id=customer.tax_id,
                customer_tax_condition=customer.tax_condition,
                fiscal_profile=fiscal_profile,
            ),
            collected_amount=collected_amount,
            tendered_amount=tendered,
            change_amount=change,
            cash_account_name=cash_account_name,
        )

    # ─────────────────────────────────────────────────────────────────
    # 3. AGENDA OPERATIVA DE VENCIMIENTOS, CHEQUES Y RECORDATORIOS
    # ─────────────────────────────────────────────────────────────────
    def list_agenda_overview(
        self,
        *,
        urgency: AgendaUrgencyStatus | None = None,
        kind: AgendaItemKind | None = None,
        include_completed: bool = True,
    ) -> AgendaOverviewDto:
        today = today_argentina()
        all_items = self._agenda_repo.list_all()
        customers_map = {c.id: c.name for c in self._customer_repo.list_all()}
        suppliers_map = {s.id: s.name for s in self._supplier_repo.list_all()}

        overdue_count = 0
        today_count = 0
        upcoming_count = 0
        completed_count = 0
        pending_total = Decimal("0.00")
        overdue_total = Decimal("0.00")

        enriched: list[AgendaItemResponseDto] = []
        for entity in all_items:
            status = entity.urgency_status(today)
            if status == AgendaUrgencyStatus.COMPLETED:
                completed_count += 1
            else:
                if entity.amount is not None:
                    pending_total = quantize_money(pending_total + entity.amount)
                if status == AgendaUrgencyStatus.OVERDUE:
                    overdue_count += 1
                    if entity.amount is not None:
                        overdue_total = quantize_money(overdue_total + entity.amount)
                elif status == AgendaUrgencyStatus.TODAY:
                    today_count += 1
                elif status == AgendaUrgencyStatus.UPCOMING:
                    upcoming_count += 1

            if not include_completed and entity.is_completed:
                continue
            if urgency is not None and status != urgency:
                continue
            if kind is not None and entity.kind != kind:
                continue

            enriched.append(
                AgendaItemResponseDto.from_entity(
                    entity,
                    reference_day=today,
                    customer_name=(
                        customers_map.get(entity.customer_id)
                        if entity.customer_id
                        else None
                    ),
                    supplier_name=(
                        suppliers_map.get(entity.supplier_id)
                        if entity.supplier_id
                        else None
                    ),
                )
            )

        return AgendaOverviewDto(
            reference_day=today,
            overdue_count=overdue_count,
            today_count=today_count,
            upcoming_7d_count=upcoming_count,
            completed_count=completed_count,
            pending_total_amount=pending_total,
            overdue_total_amount=overdue_total,
            items=enriched,
        )

    def create_agenda_item(
        self, dto: CreateAgendaItemDto, actor_id: UUID
    ) -> AgendaItemResponseDto:
        cust_name, sup_name = self._validate_linked_parties(
            dto.customer_id, dto.supplier_id
        )
        saved = self._agenda_repo.save(
            AgendaItem(
                title=dto.title,
                kind=dto.kind,
                due_date=dto.due_date,
                amount=dto.amount,
                customer_id=dto.customer_id,
                supplier_id=dto.supplier_id,
                notes=dto.notes,
                created_by_id=actor_id,
            )
        )
        return AgendaItemResponseDto.from_entity(
            saved,
            reference_day=today_argentina(),
            customer_name=cust_name,
            supplier_name=sup_name,
        )

    def update_agenda_item(
        self, item_id: UUID, dto: UpdateAgendaItemDto
    ) -> AgendaItemResponseDto:
        item = self._require_agenda_item(item_id)
        cust_name, sup_name = self._validate_linked_parties(
            dto.customer_id, dto.supplier_id
        )
        item.update_details(
            title=dto.title,
            kind=dto.kind,
            due_date=dto.due_date,
            amount=dto.amount,
            customer_id=dto.customer_id,
            supplier_id=dto.supplier_id,
            notes=dto.notes,
        )
        saved = self._agenda_repo.save(item)
        return AgendaItemResponseDto.from_entity(
            saved,
            reference_day=today_argentina(),
            customer_name=cust_name,
            supplier_name=sup_name,
        )

    def set_agenda_item_completed(
        self, item_id: UUID, is_completed: bool
    ) -> AgendaItemResponseDto:
        item = self._require_agenda_item(item_id)
        item.set_completed(is_completed)
        saved = self._agenda_repo.save(item)
        cust_name, sup_name = self._resolve_party_names(
            saved.customer_id, saved.supplier_id
        )
        return AgendaItemResponseDto.from_entity(
            saved,
            reference_day=today_argentina(),
            customer_name=cust_name,
            supplier_name=sup_name,
        )

    def delete_agenda_item(self, item_id: UUID) -> None:
        item = self._require_agenda_item(item_id)
        self._agenda_repo.delete(item.id)

    # ─────────────────────────────────────────────────────────────────
    # HELPERS INTERNOS
    # ─────────────────────────────────────────────────────────────────
    def _require_price_list(self, price_list_id: UUID) -> PriceList:
        pl = self._price_list_repo.get_by_id(price_list_id)
        if pl is None:
            raise NotFoundError("La lista de precios seleccionada no existe.")
        return pl

    def _require_agenda_item(self, item_id: UUID) -> AgendaItem:
        item = self._agenda_repo.get_by_id(item_id)
        if item is None:
            raise NotFoundError("El ítem de agenda solicitado no existe.")
        return item

    def _require_product(self, product_id: UUID) -> Product:
        prod = self._product_repo.get_by_id(product_id)
        if prod is None:
            raise NotFoundError("Uno de los productos del ticket no existe.")
        return prod

    def _resolve_or_create_pos_customer(self, customer_id: UUID | None) -> Customer:
        if customer_id is not None:
            cust = self._customer_repo.get_by_id(customer_id)
            if cust is None:
                raise NotFoundError("El cliente seleccionado no existe.")
            return cust

        existing = self._customer_repo.get_by_name(DEFAULT_POS_CUSTOMER_NAME)
        if existing is not None:
            return existing

        fallback = self._customer_repo.get_by_name("Consumidor Final Anónimo")
        if fallback is not None:
            return fallback

        return self._customer_repo.save(
            Customer(
                name=DEFAULT_POS_CUSTOMER_NAME,
                tax_condition=TaxCondition.CONSUMIDOR_FINAL,
            )
        )

    def _validate_linked_parties(
        self, customer_id: UUID | None, supplier_id: UUID | None
    ) -> tuple[str | None, str | None]:
        if customer_id is not None and supplier_id is not None:
            raise BusinessRuleViolationError(
                "Un vencimiento o recordatorio solo puede vincularse a un cliente o a un proveedor."
            )
        cust_name: str | None = None
        sup_name: str | None = None
        if customer_id is not None:
            cust = self._customer_repo.get_by_id(customer_id)
            if cust is None:
                raise NotFoundError("El cliente vinculado no existe.")
            cust_name = cust.name
        if supplier_id is not None:
            sup = self._supplier_repo.get_by_id(supplier_id)
            if sup is None:
                raise NotFoundError("El proveedor vinculado no existe.")
            sup_name = sup.name
        return cust_name, sup_name

    def _resolve_party_names(
        self, customer_id: UUID | None, supplier_id: UUID | None
    ) -> tuple[str | None, str | None]:
        cust = self._customer_repo.get_by_id(customer_id) if customer_id else None
        sup = self._supplier_repo.get_by_id(supplier_id) if supplier_id else None
        return (cust.name if cust else None, sup.name if sup else None)

    def _allow_negative_stock(self) -> bool:
        if self._settings_repo is None:
            return True
        cfg = self._settings_repo.get_singleton()
        return cfg.allow_negative_stock_delivery if cfg is not None else True

    def _get_sale_prefix(self) -> str:
        if self._settings_repo is None:
            return "S"
        cfg = self._settings_repo.get_singleton()
        return cfg.sale_order_prefix if cfg is not None else "S"

    def _get_fiscal_profile(self) -> FiscalProfile | None:
        if self._fiscal_repo is None:
            return None
        return self._fiscal_repo.get_singleton()

    def _resolve_invoice_type(
        self,
        *,
        customer: Customer,
        fiscal_profile: FiscalProfile | None,
        force_x: bool,
    ) -> ArgentineInvoiceType:
        if force_x or fiscal_profile is None:
            return ArgentineInvoiceType.COMPROBANTE_X
        return ArgentineInvoiceType.resolve(
            is_fiscal_enabled=fiscal_profile.is_fiscal_enabled,
            issuer_condition=fiscal_profile.tax_condition,
            receiver_condition=customer.tax_condition,
        )
