"""Servicio de Aplicación para Directorio 360°, Cuentas Corrientes FIFO y Notas de Crédito (#50)."""

import base64
import binascii
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from app.application.dtos.account_dto import (
    AccountDirectoryItemDto,
    AccountsDirectoryOverviewDto,
    AccountStatementDto,
    CreateCreditNoteDto,
    CreditNoteResponseDto,
    FifoAccountPaymentDto,
    FifoAllocationItemDto,
    FifoPaymentResultDto,
    ImportContactsFileDto,
    ImportContactsResultDto,
    OpenOrderBalanceDto,
    OpenOrderLinePreviewDto,
    StatementEntryDto,
    StatementEntryKind,
)
from app.application.interfaces.account_repository import CreditNoteRepository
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
from app.application.interfaces.sales_repository import (
    CustomerRepository,
    SaleOrderRepository,
)
from app.application.interfaces.settings_repository import SystemSettingsRepository
from app.application.services.party_tabular_io import parse_party_table
from app.application.services.product_tabular_io import write_csv_bytes, write_xlsx_bytes
from app.domain.entities.accounts import CreditNote, CreditNoteLine
from app.domain.entities.cash import CashMovement, ExpenseCategory
from app.domain.entities.catalog import Product, StockMovement, quantize_money
from app.domain.entities.promotions import ARGENTINA_TZ
from app.domain.entities.purchases import Supplier
from app.domain.entities.sales import Customer
from app.domain.enums import (
    CashMovementType,
    CreditSettlementMode,
    OrderDeliveryStatus,
    OrderType,
    StockMovementType,
)
from app.domain.exceptions import BusinessRuleViolationError, NotFoundError

MERCHANDISE_EXPENSE_CATEGORY_NAME = "Compra de Mercadería"

_ENTRY_PRIORITY: dict[StatementEntryKind, int] = {
    "ORDER": 0,
    "PAYMENT": 1,
    "ADVANCE": 2,
    "CREDIT_NOTE": 3,
    "REFUND": 4,
}


@dataclass(frozen=True)
class _RawLedgerEvent:
    occurred_at: datetime
    entry_type: StatementEntryKind
    reference: str
    description: str
    debit: Decimal
    credit: Decimal


class AccountService:
    """Orquesta vista 360° de contactos, extractos cronológicos, cobros/pagos FIFO y devoluciones."""  # noqa: E501

    def __init__(
        self,
        customer_repo: CustomerRepository,
        sale_order_repo: SaleOrderRepository,
        supplier_repo: SupplierRepository,
        purchase_order_repo: PurchaseOrderRepository,
        credit_note_repo: CreditNoteRepository,
        product_repo: ProductRepository,
        stock_movement_repo: StockMovementRepository,
        cash_account_repo: CashAccountRepository,
        cash_movement_repo: CashMovementRepository,
        expense_category_repo: ExpenseCategoryRepository,
        settings_repo: SystemSettingsRepository | None = None,
    ) -> None:
        self._customer_repo = customer_repo
        self._sale_order_repo = sale_order_repo
        self._supplier_repo = supplier_repo
        self._purchase_order_repo = purchase_order_repo
        self._credit_note_repo = credit_note_repo
        self._product_repo = product_repo
        self._stock_movement_repo = stock_movement_repo
        self._cash_account_repo = cash_account_repo
        self._cash_movement_repo = cash_movement_repo
        self._expense_category_repo = expense_category_repo
        self._settings_repo = settings_repo

    def list_contacts_directory(
        self,
        *,
        party_type: Literal["ALL", "CUSTOMER", "SUPPLIER"] = "ALL",
        only_with_balance: bool = False,
        search: str | None = None,
    ) -> AccountsDirectoryOverviewDto:
        customers = self._customer_repo.list_all()
        suppliers = self._supplier_repo.list_all()
        sales = [
            o
            for o in self._sale_order_repo.list_all()
            if o.delivery_status != OrderDeliveryStatus.CANCELLED
        ]
        purchases = [
            o
            for o in self._purchase_order_repo.list_all()
            if o.delivery_status != OrderDeliveryStatus.CANCELLED
        ]
        credit_notes = self._credit_note_repo.list_all()
        movements = self._cash_movement_repo.list_all()

        sales_by_cust: dict[UUID, list] = {}
        for o in sales:
            sales_by_cust.setdefault(o.customer_id, []).append(o)

        purch_by_sup: dict[UUID, list] = {}
        for p in purchases:
            purch_by_sup.setdefault(p.supplier_id, []).append(p)

        cn_by_cust: dict[UUID, list[CreditNote]] = {}
        cn_by_sup: dict[UUID, list[CreditNote]] = {}
        for cn in credit_notes:
            if cn.customer_id is not None:
                cn_by_cust.setdefault(cn.customer_id, []).append(cn)
            elif cn.supplier_id is not None:
                cn_by_sup.setdefault(cn.supplier_id, []).append(cn)

        adv_by_cust: dict[UUID, Decimal] = {}
        adv_by_sup: dict[UUID, Decimal] = {}
        for mov in movements:
            if (
                mov.sale_order_id is None
                and mov.customer_id is not None
                and mov.movement_type == CashMovementType.CUSTOMER_PAYMENT
            ):
                prev = adv_by_cust.get(mov.customer_id, Decimal("0.00"))
                adv_by_cust[mov.customer_id] = quantize_money(prev + mov.amount)
            elif (
                mov.purchase_order_id is None
                and mov.supplier_id is not None
                and mov.movement_type == CashMovementType.SUPPLIER_PAYMENT
            ):
                prev = adv_by_sup.get(mov.supplier_id, Decimal("0.00"))
                adv_by_sup[mov.supplier_id] = quantize_money(prev + mov.amount)

        all_items: list[AccountDirectoryItemDto] = []
        total_receivable = Decimal("0.00")
        total_payable = Decimal("0.00")
        cust_debt_cnt = 0
        sup_debt_cnt = 0

        for cust in customers:
            c_orders = sales_by_cust.get(cust.id, [])
            c_notes = cn_by_cust.get(cust.id, [])
            billed = quantize_money(
                sum((o.total_amount for o in c_orders), Decimal("0.00"))
            )
            paid_on_orders = quantize_money(
                sum((o.paid_amount for o in c_orders), Decimal("0.00"))
            )
            credited = quantize_money(
                sum((n.total_amount for n in c_notes), Decimal("0.00"))
            )
            pending_debt = quantize_money(
                sum((o.remaining_amount for o in c_orders), Decimal("0.00"))
            )
            unapplied_cn = quantize_money(
                sum((n.unapplied_credit_amount for n in c_notes), Decimal("0.00"))
            )
            advances = adv_by_cust.get(cust.id, Decimal("0.00"))
            credit_favor = quantize_money(unapplied_cn + advances)
            net_bal = quantize_money(pending_debt - credit_favor)
            open_cnt = sum(1 for o in c_orders if o.remaining_amount > Decimal("0.00"))

            if pending_debt > Decimal("0.00"):
                total_receivable = quantize_money(total_receivable + pending_debt)
                cust_debt_cnt += 1

            timestamps = [o.created_at for o in c_orders] + [n.created_at for n in c_notes]
            last_act = max(timestamps) if timestamps else None

            if party_type in ("ALL", "CUSTOMER"):
                all_items.append(
                    AccountDirectoryItemDto(
                        party_id=cust.id,
                        party_type="CUSTOMER",
                        name=cust.name,
                        city=cust.city,
                        address=cust.address,
                        phone=cust.phone,
                        email=cust.email,
                        tax_id=cust.tax_id,
                        tax_condition=cust.tax_condition,
                        orders_count=len(c_orders),
                        open_orders_count=open_cnt,
                        total_billed=billed,
                        total_paid=quantize_money(paid_on_orders + advances),
                        total_credited=credited,
                        pending_debt=pending_debt,
                        credit_in_favor=credit_favor,
                        net_balance=net_bal,
                        last_activity_at=last_act,
                    )
                )

        for sup in suppliers:
            s_orders = purch_by_sup.get(sup.id, [])
            s_notes = cn_by_sup.get(sup.id, [])
            billed = quantize_money(
                sum((o.total_amount for o in s_orders), Decimal("0.00"))
            )
            paid_on_orders = quantize_money(
                sum((o.paid_amount for o in s_orders), Decimal("0.00"))
            )
            credited = quantize_money(
                sum((n.total_amount for n in s_notes), Decimal("0.00"))
            )
            pending_debt = quantize_money(
                sum((o.remaining_amount for o in s_orders), Decimal("0.00"))
            )
            unapplied_cn = quantize_money(
                sum((n.unapplied_credit_amount for n in s_notes), Decimal("0.00"))
            )
            advances = adv_by_sup.get(sup.id, Decimal("0.00"))
            credit_favor = quantize_money(unapplied_cn + advances)
            net_bal = quantize_money(pending_debt - credit_favor)
            open_cnt = sum(1 for o in s_orders if o.remaining_amount > Decimal("0.00"))

            if pending_debt > Decimal("0.00"):
                total_payable = quantize_money(total_payable + pending_debt)
                sup_debt_cnt += 1

            timestamps = [o.created_at for o in s_orders] + [n.created_at for n in s_notes]
            last_act = max(timestamps) if timestamps else None

            if party_type in ("ALL", "SUPPLIER"):
                all_items.append(
                    AccountDirectoryItemDto(
                        party_id=sup.id,
                        party_type="SUPPLIER",
                        name=sup.name,
                        city=sup.city,
                        address=None,
                        phone=None,
                        email=None,
                        tax_id=sup.tax_id,
                        tax_condition=sup.tax_condition,
                        orders_count=len(s_orders),
                        open_orders_count=open_cnt,
                        total_billed=billed,
                        total_paid=quantize_money(paid_on_orders + advances),
                        total_credited=credited,
                        pending_debt=pending_debt,
                        credit_in_favor=credit_favor,
                        net_balance=net_bal,
                        last_activity_at=last_act,
                    )
                )

        needle = search.strip().lower() if search and search.strip() else None
        filtered: list[AccountDirectoryItemDto] = []
        for item in all_items:
            if only_with_balance and item.net_balance == Decimal("0.00"):
                continue
            if needle:
                haystack = " ".join(
                    filter(
                        None,
                        [item.name, item.city, item.tax_id, item.phone, item.address],
                    )
                ).lower()
                if needle not in haystack:
                    continue
            filtered.append(item)

        filtered.sort(key=lambda x: (-abs(x.net_balance), x.name.lower()))

        return AccountsDirectoryOverviewDto(
            total_receivable=total_receivable,
            total_payable=total_payable,
            customers_with_debt_count=cust_debt_cnt,
            suppliers_with_debt_count=sup_debt_cnt,
            credit_notes_count=len(credit_notes),
            items=filtered,
        )

    def get_customer_statement(
        self,
        customer_id: UUID,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> AccountStatementDto:
        self._validate_date_window(start_date, end_date)
        customer = self._customer_repo.get_by_id(customer_id)
        if customer is None:
            raise NotFoundError("El cliente solicitado no existe.")

        orders = [
            o
            for o in self._sale_order_repo.list_all(customer_id=customer.id)
            if o.delivery_status != OrderDeliveryStatus.CANCELLED
        ]
        order_by_id = {o.id: o for o in orders}
        notes = self._credit_note_repo.list_all(
            order_type=OrderType.SALE, customer_id=customer.id
        )
        movements = self._cash_movement_repo.list_all()
        products_info = {p.id: (p.code, p.name) for p in self._product_repo.list_all()}

        raw_events: list[_RawLedgerEvent] = []
        for ord_item in orders:
            raw_events.append(
                _RawLedgerEvent(
                    occurred_at=ord_item.created_at,
                    entry_type="ORDER",
                    reference=ord_item.order_number,
                    description=f"Pedido de Venta {ord_item.order_number}",
                    debit=ord_item.total_amount,
                    credit=Decimal("0.00"),
                )
            )

        for mov in movements:
            if (
                mov.sale_order_id is not None
                and mov.sale_order_id in order_by_id
                and mov.movement_type == CashMovementType.CUSTOMER_PAYMENT
            ):
                ref_num = order_by_id[mov.sale_order_id].order_number
                raw_events.append(
                    _RawLedgerEvent(
                        occurred_at=mov.occurred_at,
                        entry_type="PAYMENT",
                        reference=ref_num,
                        description=mov.description or f"Cobro {ref_num}",
                        debit=Decimal("0.00"),
                        credit=mov.amount,
                    )
                )
            elif (
                mov.sale_order_id is None
                and mov.customer_id == customer.id
                and mov.movement_type == CashMovementType.CUSTOMER_PAYMENT
            ):
                raw_events.append(
                    _RawLedgerEvent(
                        occurred_at=mov.occurred_at,
                        entry_type="ADVANCE",
                        reference="ANTICIPO",
                        description=mov.description or "Cobro a cuenta / Anticipo",
                        debit=Decimal("0.00"),
                        credit=mov.amount,
                    )
                )
            elif (
                mov.customer_id == customer.id
                and mov.movement_type == CashMovementType.CUSTOMER_REFUND
            ):
                raw_events.append(
                    _RawLedgerEvent(
                        occurred_at=mov.occurred_at,
                        entry_type="REFUND",
                        reference="REEMBOLSO",
                        description=mov.description or "Devolución de dinero por Caja",
                        debit=mov.amount,
                        credit=Decimal("0.00"),
                    )
                )

        for cn in notes:
            reason_suffix = f" ({cn.reason})" if cn.reason else ""
            raw_events.append(
                _RawLedgerEvent(
                    occurred_at=cn.created_at,
                    entry_type="CREDIT_NOTE",
                    reference=cn.credit_note_number,
                    description=f"Nota de Crédito {cn.credit_note_number}{reason_suffix}",
                    debit=Decimal("0.00"),
                    credit=cn.total_amount,
                )
            )

        opening, tot_debit, tot_credit, closing, entries = self._compile_statement_entries(
            raw_events, start_date=start_date, end_date=end_date
        )

        recent_orders = [
            OpenOrderBalanceDto(
                order_id=o.id,
                order_number=o.order_number,
                created_at=o.created_at,
                delivery_status=o.delivery_status,
                payment_status=o.payment_status,
                total_amount=o.total_amount,
                paid_amount=o.paid_amount,
                remaining_amount=o.remaining_amount,
                lines=[
                    OpenOrderLinePreviewDto(
                        product_id=ln.product_id,
                        product_code=products_info.get(ln.product_id, ("?", "Producto"))[0],
                        product_name=products_info.get(ln.product_id, ("?", "Producto"))[1],
                        quantity=ln.quantity,
                        unit_amount=ln.unit_price,
                    )
                    for ln in o.lines
                ],
            )
            for o in orders[:25]
        ]

        return AccountStatementDto(
            company_name=self._get_company_name(),
            party_id=customer.id,
            party_type="CUSTOMER",
            party_name=customer.name,
            tax_id=customer.tax_id,
            tax_condition=customer.tax_condition,
            city=customer.city,
            address=customer.address,
            phone=customer.phone,
            email=customer.email,
            start_date=start_date,
            end_date=end_date,
            opening_balance=opening,
            total_debit=tot_debit,
            total_credit=tot_credit,
            closing_balance=closing,
            orders_count=len(orders),
            open_orders_count=sum(
                1 for o in orders if o.remaining_amount > Decimal("0.00")
            ),
            recent_orders=recent_orders,
            entries=entries,
        )

    def get_supplier_statement(
        self,
        supplier_id: UUID,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> AccountStatementDto:
        self._validate_date_window(start_date, end_date)
        supplier = self._supplier_repo.get_by_id(supplier_id)
        if supplier is None:
            raise NotFoundError("El proveedor solicitado no existe.")

        orders = [
            o
            for o in self._purchase_order_repo.list_all(supplier_id=supplier.id)
            if o.delivery_status != OrderDeliveryStatus.CANCELLED
        ]
        order_by_id = {o.id: o for o in orders}
        notes = self._credit_note_repo.list_all(
            order_type=OrderType.PURCHASE, supplier_id=supplier.id
        )
        movements = self._cash_movement_repo.list_all()
        products_info = {p.id: (p.code, p.name) for p in self._product_repo.list_all()}

        raw_events: list[_RawLedgerEvent] = []
        for ord_item in orders:
            raw_events.append(
                _RawLedgerEvent(
                    occurred_at=ord_item.created_at,
                    entry_type="ORDER",
                    reference=ord_item.order_number,
                    description=f"Pedido de Compra {ord_item.order_number}",
                    debit=ord_item.total_amount,
                    credit=Decimal("0.00"),
                )
            )

        for mov in movements:
            if (
                mov.purchase_order_id is not None
                and mov.purchase_order_id in order_by_id
                and mov.movement_type == CashMovementType.SUPPLIER_PAYMENT
            ):
                ref_num = order_by_id[mov.purchase_order_id].order_number
                raw_events.append(
                    _RawLedgerEvent(
                        occurred_at=mov.occurred_at,
                        entry_type="PAYMENT",
                        reference=ref_num,
                        description=mov.description or f"Pago {ref_num}",
                        debit=Decimal("0.00"),
                        credit=mov.amount,
                    )
                )
            elif (
                mov.purchase_order_id is None
                and mov.supplier_id == supplier.id
                and mov.movement_type == CashMovementType.SUPPLIER_PAYMENT
            ):
                raw_events.append(
                    _RawLedgerEvent(
                        occurred_at=mov.occurred_at,
                        entry_type="ADVANCE",
                        reference="ANTICIPO",
                        description=mov.description or "Pago a cuenta a proveedor",
                        debit=Decimal("0.00"),
                        credit=mov.amount,
                    )
                )
            elif (
                mov.supplier_id == supplier.id
                and mov.movement_type == CashMovementType.SUPPLIER_REFUND
            ):
                raw_events.append(
                    _RawLedgerEvent(
                        occurred_at=mov.occurred_at,
                        entry_type="REFUND",
                        reference="REINTEGRO",
                        description=mov.description or "Reintegro recibido en Caja",
                        debit=mov.amount,
                        credit=Decimal("0.00"),
                    )
                )

        for cn in notes:
            reason_suffix = f" ({cn.reason})" if cn.reason else ""
            raw_events.append(
                _RawLedgerEvent(
                    occurred_at=cn.created_at,
                    entry_type="CREDIT_NOTE",
                    reference=cn.credit_note_number,
                    description=f"Nota de Crédito {cn.credit_note_number}{reason_suffix}",
                    debit=Decimal("0.00"),
                    credit=cn.total_amount,
                )
            )

        opening, tot_debit, tot_credit, closing, entries = self._compile_statement_entries(
            raw_events, start_date=start_date, end_date=end_date
        )

        recent_orders = [
            OpenOrderBalanceDto(
                order_id=o.id,
                order_number=o.order_number,
                created_at=o.created_at,
                delivery_status=o.delivery_status,
                payment_status=o.payment_status,
                total_amount=o.total_amount,
                paid_amount=o.paid_amount,
                remaining_amount=o.remaining_amount,
                lines=[
                    OpenOrderLinePreviewDto(
                        product_id=ln.product_id,
                        product_code=products_info.get(ln.product_id, ("?", "Producto"))[0],
                        product_name=products_info.get(ln.product_id, ("?", "Producto"))[1],
                        quantity=ln.quantity,
                        unit_amount=ln.unit_cost,
                    )
                    for ln in o.lines
                ],
            )
            for o in orders[:25]
        ]

        return AccountStatementDto(
            company_name=self._get_company_name(),
            party_id=supplier.id,
            party_type="SUPPLIER",
            party_name=supplier.name,
            tax_id=supplier.tax_id,
            tax_condition=supplier.tax_condition,
            city=supplier.city,
            address=None,
            phone=None,
            email=None,
            start_date=start_date,
            end_date=end_date,
            opening_balance=opening,
            total_debit=tot_debit,
            total_credit=tot_credit,
            closing_balance=closing,
            orders_count=len(orders),
            open_orders_count=sum(
                1 for o in orders if o.remaining_amount > Decimal("0.00")
            ),
            recent_orders=recent_orders,
            entries=entries,
        )

    def apply_customer_fifo_payment(
        self,
        customer_id: UUID,
        dto: FifoAccountPaymentDto,
        actor_id: UUID,
    ) -> FifoPaymentResultDto:
        """Aplica un cobro global 'a cuenta' de cliente sobre pedidos impagos del más antiguo al más nuevo."""  # noqa: E501
        customer = self._customer_repo.get_by_id(customer_id)
        if customer is None:
            raise NotFoundError("El cliente seleccionado no existe.")
        account = self._cash_account_repo.get_by_id(dto.cash_account_id)
        if account is None:
            raise NotFoundError("La caja o cuenta seleccionada no existe.")
        if not account.is_active:
            raise BusinessRuleViolationError(
                f"La cuenta '{account.name}' está archivada/inactiva."
            )

        total_amount = quantize_money(Decimal(dto.amount))
        open_orders = [
            o
            for o in self._sale_order_repo.list_all(customer_id=customer.id)
            if o.delivery_status != OrderDeliveryStatus.CANCELLED
            and o.remaining_amount > Decimal("0.00")
        ]
        open_orders.sort(key=lambda o: (o.created_at, o.order_number))

        remaining_to_apply = total_amount
        applied_sum = Decimal("0.00")
        allocations: list[FifoAllocationItemDto] = []
        clean_desc = dto.description.strip() if dto.description else ""
        note_detail = f" - {clean_desc}" if clean_desc else ""

        for order in open_orders:
            if remaining_to_apply <= Decimal("0.00"):
                break
            slice_amt = min(remaining_to_apply, order.remaining_amount)
            order.register_payment(slice_amt)
            saved_order = self._sale_order_repo.save(order, commit=False)

            resulting_bal = account.credit(slice_amt)
            self._cash_movement_repo.save(
                CashMovement(
                    cash_account_id=account.id,
                    movement_type=CashMovementType.CUSTOMER_PAYMENT,
                    amount=slice_amt,
                    resulting_balance=resulting_bal,
                    created_by_id=actor_id,
                    sale_order_id=saved_order.id,
                    description=(
                        f"Cobro a cuenta FIFO {saved_order.order_number} "
                        f"({customer.name}){note_detail}"
                    ),
                ),
                commit=False,
            )

            remaining_to_apply = quantize_money(remaining_to_apply - slice_amt)
            applied_sum = quantize_money(applied_sum + slice_amt)
            allocations.append(
                FifoAllocationItemDto(
                    order_id=saved_order.id,
                    order_number=saved_order.order_number,
                    applied_amount=slice_amt,
                    remaining_after=saved_order.remaining_amount,
                    payment_status_after=saved_order.payment_status,
                )
            )

        if remaining_to_apply > Decimal("0.00"):
            resulting_bal = account.credit(remaining_to_apply)
            self._cash_movement_repo.save(
                CashMovement(
                    cash_account_id=account.id,
                    movement_type=CashMovementType.CUSTOMER_PAYMENT,
                    amount=remaining_to_apply,
                    resulting_balance=resulting_bal,
                    created_by_id=actor_id,
                    customer_id=customer.id,
                    description=(
                        f"Anticipo a cuenta / Saldo a favor ({customer.name}){note_detail}"
                    ),
                ),
                commit=False,
            )

        self._cash_account_repo.save(account, commit=True)

        return FifoPaymentResultDto(
            party_id=customer.id,
            party_type="CUSTOMER",
            party_name=customer.name,
            total_amount=total_amount,
            applied_to_orders_amount=applied_sum,
            advance_credit_amount=remaining_to_apply,
            allocations=allocations,
        )

    def apply_supplier_fifo_payment(
        self,
        supplier_id: UUID,
        dto: FifoAccountPaymentDto,
        actor_id: UUID,
    ) -> FifoPaymentResultDto:
        """Aplica un pago global 'a cuenta' a proveedor sobre boletas impagas en orden FIFO."""
        supplier = self._supplier_repo.get_by_id(supplier_id)
        if supplier is None:
            raise NotFoundError("El proveedor seleccionado no existe.")
        account = self._cash_account_repo.get_by_id(dto.cash_account_id)
        if account is None:
            raise NotFoundError("La caja o cuenta seleccionada no existe.")
        if not account.is_active:
            raise BusinessRuleViolationError(
                f"La cuenta '{account.name}' está archivada/inactiva."
            )

        total_amount = quantize_money(Decimal(dto.amount))
        open_orders = [
            o
            for o in self._purchase_order_repo.list_all(supplier_id=supplier.id)
            if o.delivery_status != OrderDeliveryStatus.CANCELLED
            and o.remaining_amount > Decimal("0.00")
        ]
        open_orders.sort(key=lambda o: (o.created_at, o.order_number))

        merch_cat_id = self._ensure_merchandise_expense_category()
        remaining_to_apply = total_amount
        applied_sum = Decimal("0.00")
        allocations: list[FifoAllocationItemDto] = []
        clean_desc = dto.description.strip() if dto.description else ""
        note_detail = f" - {clean_desc}" if clean_desc else ""

        for order in open_orders:
            if remaining_to_apply <= Decimal("0.00"):
                break
            slice_amt = min(remaining_to_apply, order.remaining_amount)
            order.register_payment(slice_amt)
            saved_order = self._purchase_order_repo.save(order, commit=False)

            resulting_bal = account.debit(slice_amt)
            self._cash_movement_repo.save(
                CashMovement(
                    cash_account_id=account.id,
                    movement_type=CashMovementType.SUPPLIER_PAYMENT,
                    amount=slice_amt,
                    resulting_balance=resulting_bal,
                    created_by_id=actor_id,
                    expense_category_id=merch_cat_id,
                    purchase_order_id=saved_order.id,
                    description=(
                        f"Pago a cuenta FIFO {saved_order.order_number} "
                        f"({supplier.name}){note_detail}"
                    ),
                ),
                commit=False,
            )

            remaining_to_apply = quantize_money(remaining_to_apply - slice_amt)
            applied_sum = quantize_money(applied_sum + slice_amt)
            allocations.append(
                FifoAllocationItemDto(
                    order_id=saved_order.id,
                    order_number=saved_order.order_number,
                    applied_amount=slice_amt,
                    remaining_after=saved_order.remaining_amount,
                    payment_status_after=saved_order.payment_status,
                )
            )

        if remaining_to_apply > Decimal("0.00"):
            resulting_bal = account.debit(remaining_to_apply)
            self._cash_movement_repo.save(
                CashMovement(
                    cash_account_id=account.id,
                    movement_type=CashMovementType.SUPPLIER_PAYMENT,
                    amount=remaining_to_apply,
                    resulting_balance=resulting_bal,
                    created_by_id=actor_id,
                    expense_category_id=merch_cat_id,
                    supplier_id=supplier.id,
                    description=(
                        f"Anticipo a cuenta a proveedor ({supplier.name}){note_detail}"
                    ),
                ),
                commit=False,
            )

        self._cash_account_repo.save(account, commit=True)

        return FifoPaymentResultDto(
            party_id=supplier.id,
            party_type="SUPPLIER",
            party_name=supplier.name,
            total_amount=total_amount,
            applied_to_orders_amount=applied_sum,
            advance_credit_amount=remaining_to_apply,
            allocations=allocations,
        )

    def create_credit_note(
        self,
        dto: CreateCreditNoteDto,
        actor_id: UUID,
    ) -> CreditNoteResponseDto:
        """Emite una Nota de Crédito / Devolución con impacto opcional en Kardex y liquidación ACID."""  # noqa: E501
        products_by_id: dict[UUID, Product] = {}
        products_info: dict[UUID, tuple[str, str]] = {}
        note_lines: list[CreditNoteLine] = []

        for line_dto in dto.lines:
            product = products_by_id.get(line_dto.product_id) or self._product_repo.get_by_id(
                line_dto.product_id
            )
            if product is None:
                raise NotFoundError(
                    f"No se encontró el producto '{line_dto.product_id}'."
                )
            products_by_id[product.id] = product
            products_info[product.id] = (product.code, product.name)
            note_lines.append(
                CreditNoteLine(
                    product_id=product.id,
                    quantity=line_dto.quantity,
                    unit_amount=line_dto.unit_amount,
                    unit_cost_snapshot=product.cost_price_1,
                )
            )

        total_amount = quantize_money(
            sum((ln.line_total for ln in note_lines), Decimal("0.00"))
        )

        if dto.order_type == OrderType.SALE:
            return self._create_sale_credit_note(
                dto=dto,
                note_lines=note_lines,
                total_amount=total_amount,
                products_by_id=products_by_id,
                products_info=products_info,
                actor_id=actor_id,
            )

        return self._create_purchase_credit_note(
            dto=dto,
            note_lines=note_lines,
            total_amount=total_amount,
            products_by_id=products_by_id,
            products_info=products_info,
            actor_id=actor_id,
        )

    def list_credit_notes(
        self,
        *,
        order_type: OrderType | None = None,
        customer_id: UUID | None = None,
        supplier_id: UUID | None = None,
    ) -> list[CreditNoteResponseDto]:
        notes = self._credit_note_repo.list_all(
            order_type=order_type,
            customer_id=customer_id,
            supplier_id=supplier_id,
        )
        cust_names = {c.id: c.name for c in self._customer_repo.list_all()}
        sup_names = {s.id: s.name for s in self._supplier_repo.list_all()}
        sale_nums = {o.id: o.order_number for o in self._sale_order_repo.list_all()}
        purch_nums = {o.id: o.order_number for o in self._purchase_order_repo.list_all()}
        products_info = {p.id: (p.code, p.name) for p in self._product_repo.list_all()}

        result: list[CreditNoteResponseDto] = []
        for note in notes:
            if note.order_type == OrderType.SALE:
                party_name = (
                    cust_names.get(note.customer_id, "Cliente")
                    if note.customer_id
                    else "Cliente"
                )
                rel_num = (
                    sale_nums.get(note.sale_order_id) if note.sale_order_id else None
                )
            else:
                party_name = (
                    sup_names.get(note.supplier_id, "Proveedor")
                    if note.supplier_id
                    else "Proveedor"
                )
                rel_num = (
                    purch_nums.get(note.purchase_order_id)
                    if note.purchase_order_id
                    else None
                )

            result.append(
                CreditNoteResponseDto.from_entity(
                    note,
                    party_name=party_name,
                    related_order_number=rel_num,
                    products_info=products_info,
                )
            )
        return result

    def _create_sale_credit_note(
        self,
        *,
        dto: CreateCreditNoteDto,
        note_lines: list[CreditNoteLine],
        total_amount: Decimal,
        products_by_id: dict[UUID, Product],
        products_info: dict[UUID, tuple[str, str]],
        actor_id: UUID,
    ) -> CreditNoteResponseDto:
        if dto.customer_id is None:
            raise BusinessRuleViolationError(
                "Debe seleccionarse un cliente para registrar la devolución de venta."
            )
        customer = self._customer_repo.get_by_id(dto.customer_id)
        if customer is None:
            raise NotFoundError("El cliente seleccionado no existe.")

        linked_order = None
        related_order_number: str | None = None
        if dto.sale_order_id is not None:
            linked_order = self._sale_order_repo.get_by_id(dto.sale_order_id)
            if linked_order is None:
                raise NotFoundError("El pedido de venta asociado no existe.")
            if linked_order.customer_id != customer.id:
                raise BusinessRuleViolationError(
                    "El pedido de venta seleccionado pertenece a otro cliente."
                )
            if linked_order.delivery_status == OrderDeliveryStatus.CANCELLED:
                raise BusinessRuleViolationError(
                    "No se puede emitir una nota de crédito sobre un pedido cancelado."
                )
            related_order_number = linked_order.order_number

        note_number = self._credit_note_repo.next_credit_note_number("NCV-")

        if dto.restock_items:
            for ln in note_lines:
                product = products_by_id[ln.product_id]
                resulting_stock = product.apply_stock_delta(ln.quantity)
                self._product_repo.save(product, commit=False)
                ref_hint = f" s/ {related_order_number}" if related_order_number else ""
                self._stock_movement_repo.save(
                    StockMovement(
                        product_id=product.id,
                        movement_type=StockMovementType.SALE_RETURN,
                        quantity_delta=ln.quantity,
                        resulting_stock=resulting_stock,
                        created_by_id=actor_id,
                        notes=f"Devolución cliente {note_number}{ref_hint} ({customer.name})",
                    ),
                    commit=False,
                )

        applied_to_debt = Decimal("0.00")
        cash_refund = Decimal("0.00")

        if dto.settlement_mode == CreditSettlementMode.CASH_REFUND:
            if dto.cash_account_id is None:
                raise BusinessRuleViolationError(
                    "Seleccioná la caja o cuenta desde donde se devuelve el dinero."
                )
            account = self._cash_account_repo.get_by_id(dto.cash_account_id)
            if account is None:
                raise NotFoundError("La caja o cuenta seleccionada no existe.")
            if not account.is_active:
                raise BusinessRuleViolationError(
                    f"La cuenta '{account.name}' está archivada/inactiva."
                )
            cash_refund = total_amount
            resulting_bal = account.debit(cash_refund)
            self._cash_account_repo.save(account, commit=False)
            self._cash_movement_repo.save(
                CashMovement(
                    cash_account_id=account.id,
                    movement_type=CashMovementType.CUSTOMER_REFUND,
                    amount=cash_refund,
                    resulting_balance=resulting_bal,
                    created_by_id=actor_id,
                    customer_id=customer.id,
                    description=f"Reembolso devolución {note_number} a {customer.name}",
                ),
                commit=False,
            )
        else:
            remaining_credit = total_amount
            candidate_orders = []
            if linked_order is not None and linked_order.remaining_amount > Decimal("0.00"):
                candidate_orders.append(linked_order)
            other_open = [
                o
                for o in self._sale_order_repo.list_all(customer_id=customer.id)
                if o.delivery_status != OrderDeliveryStatus.CANCELLED
                and o.remaining_amount > Decimal("0.00")
                and (linked_order is None or o.id != linked_order.id)
            ]
            other_open.sort(key=lambda o: (o.created_at, o.order_number))
            candidate_orders.extend(other_open)

            for ord_item in candidate_orders:
                if remaining_credit <= Decimal("0.00"):
                    break
                impute_amt = min(remaining_credit, ord_item.remaining_amount)
                ord_item.register_payment(impute_amt)
                self._sale_order_repo.save(ord_item, commit=False)
                remaining_credit = quantize_money(remaining_credit - impute_amt)
                applied_to_debt = quantize_money(applied_to_debt + impute_amt)

        saved_note = self._credit_note_repo.save(
            CreditNote(
                credit_note_number=note_number,
                order_type=OrderType.SALE,
                customer_id=customer.id,
                sale_order_id=linked_order.id if linked_order else None,
                settlement_mode=dto.settlement_mode,
                restock_items=dto.restock_items,
                applied_to_debt_amount=applied_to_debt,
                cash_refund_amount=cash_refund,
                cash_account_id=(
                    dto.cash_account_id
                    if dto.settlement_mode == CreditSettlementMode.CASH_REFUND
                    else None
                ),
                reason=dto.reason,
                created_by_id=actor_id,
                lines=note_lines,
            ),
            commit=True,
        )

        return CreditNoteResponseDto.from_entity(
            saved_note,
            party_name=customer.name,
            related_order_number=related_order_number,
            products_info=products_info,
        )

    def _create_purchase_credit_note(
        self,
        *,
        dto: CreateCreditNoteDto,
        note_lines: list[CreditNoteLine],
        total_amount: Decimal,
        products_by_id: dict[UUID, Product],
        products_info: dict[UUID, tuple[str, str]],
        actor_id: UUID,
    ) -> CreditNoteResponseDto:
        if dto.supplier_id is None:
            raise BusinessRuleViolationError(
                "Debe seleccionarse un proveedor para registrar la devolución de compra."
            )
        supplier = self._supplier_repo.get_by_id(dto.supplier_id)
        if supplier is None:
            raise NotFoundError("El proveedor seleccionado no existe.")

        linked_order = None
        related_order_number: str | None = None
        if dto.purchase_order_id is not None:
            linked_order = self._purchase_order_repo.get_by_id(dto.purchase_order_id)
            if linked_order is None:
                raise NotFoundError("El pedido de compra asociado no existe.")
            if linked_order.supplier_id != supplier.id:
                raise BusinessRuleViolationError(
                    "El pedido de compra seleccionado pertenece a otro proveedor."
                )
            if linked_order.delivery_status == OrderDeliveryStatus.CANCELLED:
                raise BusinessRuleViolationError(
                    "No se puede emitir una nota de crédito sobre un pedido cancelado."
                )
            related_order_number = linked_order.order_number

        note_number = self._credit_note_repo.next_credit_note_number("NCC-")
        allow_negative = self._allow_negative_stock()

        if dto.restock_items:
            for ln in note_lines:
                product = products_by_id[ln.product_id]
                if not allow_negative and product.current_stock - ln.quantity < 0:
                    raise BusinessRuleViolationError(
                        f"Stock insuficiente para devolver '{product.name}' al proveedor "
                        f"(disponible: {product.current_stock}, a devolver: {ln.quantity})."
                    )
                resulting_stock = product.apply_stock_delta(-ln.quantity)
                self._product_repo.save(product, commit=False)
                ref_hint = f" s/ {related_order_number}" if related_order_number else ""
                self._stock_movement_repo.save(
                    StockMovement(
                        product_id=product.id,
                        movement_type=StockMovementType.PURCHASE_RETURN,
                        quantity_delta=-ln.quantity,
                        resulting_stock=resulting_stock,
                        created_by_id=actor_id,
                        notes=f"Devolución a proveedor {note_number}{ref_hint} ({supplier.name})",
                    ),
                    commit=False,
                )

        applied_to_debt = Decimal("0.00")
        cash_refund = Decimal("0.00")

        if dto.settlement_mode == CreditSettlementMode.CASH_REFUND:
            if dto.cash_account_id is None:
                raise BusinessRuleViolationError(
                    "Seleccioná la caja o cuenta donde ingresa el reintegro del proveedor."
                )
            account = self._cash_account_repo.get_by_id(dto.cash_account_id)
            if account is None:
                raise NotFoundError("La caja o cuenta seleccionada no existe.")
            if not account.is_active:
                raise BusinessRuleViolationError(
                    f"La cuenta '{account.name}' está archivada/inactiva."
                )
            cash_refund = total_amount
            resulting_bal = account.credit(cash_refund)
            self._cash_account_repo.save(account, commit=False)
            self._cash_movement_repo.save(
                CashMovement(
                    cash_account_id=account.id,
                    movement_type=CashMovementType.SUPPLIER_REFUND,
                    amount=cash_refund,
                    resulting_balance=resulting_bal,
                    created_by_id=actor_id,
                    supplier_id=supplier.id,
                    description=f"Reintegro proveedor {note_number} de {supplier.name}",
                ),
                commit=False,
            )
        else:
            remaining_credit = total_amount
            candidate_orders = []
            if linked_order is not None and linked_order.remaining_amount > Decimal("0.00"):
                candidate_orders.append(linked_order)
            other_open = [
                o
                for o in self._purchase_order_repo.list_all(supplier_id=supplier.id)
                if o.delivery_status != OrderDeliveryStatus.CANCELLED
                and o.remaining_amount > Decimal("0.00")
                and (linked_order is None or o.id != linked_order.id)
            ]
            other_open.sort(key=lambda o: (o.created_at, o.order_number))
            candidate_orders.extend(other_open)

            for ord_item in candidate_orders:
                if remaining_credit <= Decimal("0.00"):
                    break
                impute_amt = min(remaining_credit, ord_item.remaining_amount)
                ord_item.register_payment(impute_amt)
                self._purchase_order_repo.save(ord_item, commit=False)
                remaining_credit = quantize_money(remaining_credit - impute_amt)
                applied_to_debt = quantize_money(applied_to_debt + impute_amt)

        saved_note = self._credit_note_repo.save(
            CreditNote(
                credit_note_number=note_number,
                order_type=OrderType.PURCHASE,
                supplier_id=supplier.id,
                purchase_order_id=linked_order.id if linked_order else None,
                settlement_mode=dto.settlement_mode,
                restock_items=dto.restock_items,
                applied_to_debt_amount=applied_to_debt,
                cash_refund_amount=cash_refund,
                cash_account_id=(
                    dto.cash_account_id
                    if dto.settlement_mode == CreditSettlementMode.CASH_REFUND
                    else None
                ),
                reason=dto.reason,
                created_by_id=actor_id,
                lines=note_lines,
            ),
            commit=True,
        )

        return CreditNoteResponseDto.from_entity(
            saved_note,
            party_name=supplier.name,
            related_order_number=related_order_number,
            products_info=products_info,
        )

    @staticmethod
    def _validate_date_window(start_date: date | None, end_date: date | None) -> None:
        if start_date is not None and end_date is not None and start_date > end_date:
            raise BusinessRuleViolationError(
                "La fecha 'Desde' no puede ser posterior a la fecha 'Hasta'."
            )

    @staticmethod
    def _compile_statement_entries(
        raw_events: list[_RawLedgerEvent],
        *,
        start_date: date | None,
        end_date: date | None,
    ) -> tuple[Decimal, Decimal, Decimal, Decimal, list[StatementEntryDto]]:
        sorted_events = sorted(
            raw_events,
            key=lambda e: (e.occurred_at, _ENTRY_PRIORITY[e.entry_type], e.reference),
        )
        opening = Decimal("0.00")
        running = Decimal("0.00")
        tot_debit = Decimal("0.00")
        tot_credit = Decimal("0.00")
        entries: list[StatementEntryDto] = []

        for ev in sorted_events:
            ev_day = ev.occurred_at.astimezone(ARGENTINA_TZ).date()
            if start_date is not None and ev_day < start_date:
                opening = quantize_money(opening + ev.debit - ev.credit)
                running = opening
                continue
            if end_date is not None and ev_day > end_date:
                continue

            running = quantize_money(running + ev.debit - ev.credit)
            tot_debit = quantize_money(tot_debit + ev.debit)
            tot_credit = quantize_money(tot_credit + ev.credit)
            entries.append(
                StatementEntryDto(
                    occurred_at=ev.occurred_at,
                    entry_type=ev.entry_type,
                    reference=ev.reference,
                    description=ev.description,
                    debit=ev.debit,
                    credit=ev.credit,
                    running_balance=running,
                )
            )

        return opening, tot_debit, tot_credit, running, entries

    def _get_company_name(self) -> str:
        if self._settings_repo is not None:
            cfg = self._settings_repo.get_singleton()
            if cfg is not None and cfg.company_name.strip():
                return cfg.company_name.strip()
        return "DistriCloud"

    def _allow_negative_stock(self) -> bool:
        if self._settings_repo is not None:
            cfg = self._settings_repo.get_singleton()
            if cfg is not None:
                return cfg.allow_negative_stock
        return True

    def _ensure_merchandise_expense_category(self) -> UUID:
        existing = self._expense_category_repo.get_by_name(
            MERCHANDISE_EXPENSE_CATEGORY_NAME
        )
        if existing is not None:
            return existing.id
        created = self._expense_category_repo.save(
            ExpenseCategory(name=MERCHANDISE_EXPENSE_CATEGORY_NAME)
        )
        return created.id

    def export_contacts_directory(
        self,
        *,
        export_format: Literal["xlsx", "csv"] = "xlsx",
        party_type: Literal["ALL", "CUSTOMER", "SUPPLIER"] = "ALL",
    ) -> tuple[bytes, str, str]:
        """Exporta el directorio de Contactos distinguiendo Clientes y Proveedores (#62)."""
        overview = self.list_contacts_directory(party_type=party_type)
        headers = [
            "Tipo",
            "Nombre",
            "CUIT/CUIL/DNI",
            "Condición IVA",
            "Ciudad",
            "Dirección",
            "Teléfono",
            "Email",
            "Saldo Neto Cta. Cte.",
        ]
        rows: list[list[str | int | Decimal]] = [
            [
                "Cliente" if item.party_type == "CUSTOMER" else "Proveedor",
                item.name,
                item.tax_id or "",
                item.tax_condition.value if item.tax_condition else "",
                item.city or "",
                item.address or "",
                item.phone or "",
                item.email or "",
                item.net_balance,
            ]
            for item in overview.items
        ]
        suffix = (
            "clientes"
            if party_type == "CUSTOMER"
            else ("proveedores" if party_type == "SUPPLIER" else "contactos")
        )
        if export_format == "csv":
            return (
                write_csv_bytes(headers, rows),
                "text/csv; charset=utf-8",
                f"{suffix}_districloud.csv",
            )
        return (
            write_xlsx_bytes(headers, rows, sheet_name="Contactos"),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            f"{suffix}_districloud.xlsx",
        )

    def import_contacts_directory(
        self, dto: ImportContactsFileDto
    ) -> ImportContactsResultDto:
        """Importa Contactos distinguiendo Clientes y Proveedores por columna Tipo o default (#62)."""  # noqa: E501
        raw_b64 = dto.content_base64.strip()
        if "," in raw_b64 and raw_b64.lower().startswith("data:"):
            raw_b64 = raw_b64.split(",", 1)[1]
        try:
            raw_bytes = base64.b64decode(raw_b64, validate=False)
        except (binascii.Error, ValueError) as exc:
            raise BusinessRuleViolationError(
                "El archivo de contactos seleccionado no es válido."
            ) from exc

        rows, warnings = parse_party_table(
            dto.filename, raw_bytes, entity_label="contactos"
        )
        customers_by_name = {
            c.name.lower(): c for c in self._customer_repo.list_all()
        }
        suppliers_by_name = {
            s.name.lower(): s for s in self._supplier_repo.list_all()
        }

        cust_created = 0
        cust_updated = 0
        sup_created = 0
        sup_updated = 0
        skipped = 0

        for row in rows:
            target_type = row.party_type or dto.default_party_type
            key = row.name.lower()

            if target_type == "SUPPLIER":
                existing_sup = suppliers_by_name.get(key)
                if existing_sup is not None:
                    if not dto.update_existing:
                        skipped += 1
                        continue
                    existing_sup.update_details(
                        new_name=row.name,
                        city=row.city if row.city is not None else existing_sup.city,
                        tax_id=row.tax_id if row.tax_id is not None else existing_sup.tax_id,
                        tax_condition=(
                            row.tax_condition
                            if row.tax_condition is not None
                            else existing_sup.tax_condition
                        ),
                    )
                    saved_sup = self._supplier_repo.save(existing_sup)
                    suppliers_by_name[key] = saved_sup
                    sup_updated += 1
                else:
                    created_sup = self._supplier_repo.save(
                        Supplier(
                            name=row.name,
                            city=row.city,
                            tax_id=row.tax_id,
                            tax_condition=row.tax_condition,
                        )
                    )
                    suppliers_by_name[key] = created_sup
                    sup_created += 1
            else:
                existing_cust = customers_by_name.get(key)
                if existing_cust is not None:
                    if not dto.update_existing:
                        skipped += 1
                        continue
                    existing_cust.update_details(
                        name=row.name,
                        city=row.city if row.city is not None else existing_cust.city,
                        address=(
                            row.address
                            if row.address is not None
                            else existing_cust.address
                        ),
                        phone=row.phone if row.phone is not None else existing_cust.phone,
                        email=row.email if row.email is not None else existing_cust.email,
                        tax_id=(
                            row.tax_id if row.tax_id is not None else existing_cust.tax_id
                        ),
                        tax_condition=(
                            row.tax_condition
                            if row.tax_condition is not None
                            else existing_cust.tax_condition
                        ),
                        price_list_id=existing_cust.price_list_id,
                    )
                    saved_cust = self._customer_repo.save(existing_cust)
                    customers_by_name[key] = saved_cust
                    cust_updated += 1
                else:
                    created_cust = self._customer_repo.save(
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
                    customers_by_name[key] = created_cust
                    cust_created += 1

        return ImportContactsResultDto(
            customers_created=cust_created,
            customers_updated=cust_updated,
            suppliers_created=sup_created,
            suppliers_updated=sup_updated,
            skipped_count=skipped,
            warnings=warnings[:30],
        )
