"""Servicio de Aplicación para el Tablero Ejecutivo Operativo en vivo (#48)."""

from decimal import Decimal

from app.application.dtos.system_dto import DashboardRecentOrderDto, ExecutiveDashboardDto
from app.application.interfaces.cash_repository import (
    CashAccountRepository,
    CashMovementRepository,
)
from app.application.interfaces.catalog_repository import ProductRepository
from app.application.interfaces.commercial_repository import AgendaItemRepository
from app.application.interfaces.promotion_repository import PromotionRepository
from app.application.interfaces.purchase_repository import (
    PurchaseOrderRepository,
    SupplierRepository,
)
from app.application.interfaces.sales_repository import (
    CustomerRepository,
    SaleOrderRepository,
)
from app.application.interfaces.settings_repository import SystemSettingsRepository
from app.domain.entities.catalog import quantize_money
from app.domain.entities.promotions import ARGENTINA_TZ, today_argentina
from app.domain.enums import (
    AgendaUrgencyStatus,
    CashMovementType,
    OrderDeliveryStatus,
    PromotionStatus,
)


class DashboardService:
    """Consolida en una sola lectura el pulso diario, colas de trabajo y KPIs del negocio."""

    def __init__(
        self,
        settings_repo: SystemSettingsRepository,
        product_repo: ProductRepository,
        customer_repo: CustomerRepository,
        sale_order_repo: SaleOrderRepository,
        supplier_repo: SupplierRepository,
        purchase_order_repo: PurchaseOrderRepository,
        cash_account_repo: CashAccountRepository,
        cash_movement_repo: CashMovementRepository,
        promotion_repo: PromotionRepository,
        agenda_repo: AgendaItemRepository | None = None,
    ) -> None:
        self._settings_repo = settings_repo
        self._product_repo = product_repo
        self._customer_repo = customer_repo
        self._sale_order_repo = sale_order_repo
        self._supplier_repo = supplier_repo
        self._purchase_order_repo = purchase_order_repo
        self._cash_account_repo = cash_account_repo
        self._cash_movement_repo = cash_movement_repo
        self._promotion_repo = promotion_repo
        self._agenda_repo = agenda_repo

    def get_executive_dashboard(self) -> ExecutiveDashboardDto:
        today = today_argentina()
        month_start = today.replace(day=1)

        cfg = self._settings_repo.get_singleton()
        company_name = cfg.company_name if cfg is not None else "DistriCloud"
        min_stock_alert = cfg.default_min_stock_alert if cfg is not None else 0

        products = [p for p in self._product_repo.list_all() if p.is_active]
        customers = self._customer_repo.list_all()
        suppliers = self._supplier_repo.list_all()
        sales = self._sale_order_repo.list_all()
        purchases = self._purchase_order_repo.list_all()
        accounts = [a for a in self._cash_account_repo.list_all() if a.is_active]
        movements = self._cash_movement_repo.list_all()
        promotions = self._promotion_repo.list_all()

        cust_names = {c.id: c.name for c in customers}
        sup_names = {s.id: s.name for s in suppliers}

        sales_draft = 0
        sales_to_deliver = 0
        sales_unpaid = 0
        today_orders_count = 0
        today_sales_total = Decimal("0.00")
        month_revenue = Decimal("0.00")
        month_cogs = Decimal("0.00")
        total_receivable = Decimal("0.00")

        for order in sales:
            if order.delivery_status == OrderDeliveryStatus.CANCELLED:
                continue
            if order.delivery_status == OrderDeliveryStatus.DRAFT:
                sales_draft += 1
            elif order.delivery_status == OrderDeliveryStatus.CONFIRMED:
                sales_to_deliver += 1

            if order.remaining_amount > Decimal("0.00"):
                sales_unpaid += 1
                total_receivable = quantize_money(total_receivable + order.remaining_amount)

            effective_ar_day = (order.delivered_at or order.created_at).astimezone(
                ARGENTINA_TZ
            ).date()
            if effective_ar_day == today:
                today_orders_count += 1
                today_sales_total = quantize_money(today_sales_total + order.total_amount)

            if order.delivery_status == OrderDeliveryStatus.DELIVERED:
                deliv_moment = order.delivered_at or order.created_at
                deliv_day = deliv_moment.astimezone(ARGENTINA_TZ).date()
                if month_start <= deliv_day <= today:
                    month_revenue = quantize_money(month_revenue + order.total_amount)
                    month_cogs = quantize_money(month_cogs + order.total_cost_snapshot)

        purchases_to_receive = 0
        purchases_unpaid = 0
        total_payable = Decimal("0.00")
        for p_ord in purchases:
            if p_ord.delivery_status == OrderDeliveryStatus.CANCELLED:
                continue
            if p_ord.delivery_status in (
                OrderDeliveryStatus.DRAFT,
                OrderDeliveryStatus.CONFIRMED,
            ):
                purchases_to_receive += 1
            if p_ord.remaining_amount > Decimal("0.00"):
                purchases_unpaid += 1
                total_payable = quantize_money(total_payable + p_ord.remaining_amount)

        month_expenses = Decimal("0.00")
        for mov in movements:
            if mov.movement_type == CashMovementType.OPERATING_EXPENSE:
                mov_day = mov.occurred_at.astimezone(ARGENTINA_TZ).date()
                if month_start <= mov_day <= today:
                    month_expenses = quantize_money(month_expenses + mov.amount)

        month_gross = quantize_money(month_revenue - month_cogs)
        month_net = quantize_money(month_gross - month_expenses)
        month_margin_pct = (
            quantize_money((month_net / month_revenue) * Decimal("100"))
            if month_revenue > Decimal("0.00")
            else Decimal("0.00")
        )

        total_cash = quantize_money(
            sum((a.current_balance for a in accounts), Decimal("0.00"))
        )
        critical_stock = sum(1 for p in products if p.current_stock <= min_stock_alert)
        active_promos = sum(
            1 for pr in promotions if pr.effective_status(today) == PromotionStatus.ACTIVE
        )
        agenda_overdue = 0
        agenda_today = 0
        if self._agenda_repo is not None:
            for item in self._agenda_repo.list_all():
                urg = item.urgency_status(today)
                if urg == AgendaUrgencyStatus.OVERDUE:
                    agenda_overdue += 1
                elif urg == AgendaUrgencyStatus.TODAY:
                    agenda_today += 1

        active_sales = [
            o for o in sales if o.delivery_status != OrderDeliveryStatus.CANCELLED
        ][:5]
        active_purchases = [
            o for o in purchases if o.delivery_status != OrderDeliveryStatus.CANCELLED
        ][:5]

        return ExecutiveDashboardDto(
            company_name=company_name,
            sales_draft_count=sales_draft,
            sales_to_deliver_count=sales_to_deliver,
            sales_unpaid_count=sales_unpaid,
            purchases_to_receive_count=purchases_to_receive,
            purchases_unpaid_count=purchases_unpaid,
            today_orders_count=today_orders_count,
            today_sales_total=today_sales_total,
            month_delivered_revenue=month_revenue,
            month_net_profit=month_net,
            month_net_margin_percent=month_margin_pct,
            total_cash_balance=total_cash,
            total_receivable=total_receivable,
            total_payable=total_payable,
            active_products_count=len(products),
            critical_stock_count=critical_stock,
            customers_count=len(customers),
            suppliers_count=len(suppliers),
            active_promotions_count=active_promos,
            agenda_overdue_count=agenda_overdue,
            agenda_today_count=agenda_today,
            recent_sales=[
                DashboardRecentOrderDto(
                    id=o.id,
                    order_number=o.order_number,
                    party_name=cust_names.get(o.customer_id, "Cliente"),
                    delivery_status=o.delivery_status,
                    payment_status=o.payment_status,
                    total_amount=o.total_amount,
                    remaining_amount=o.remaining_amount,
                    created_at=o.created_at,
                )
                for o in active_sales
            ],
            recent_purchases=[
                DashboardRecentOrderDto(
                    id=o.id,
                    order_number=o.order_number,
                    party_name=sup_names.get(o.supplier_id, "Proveedor"),
                    delivery_status=o.delivery_status,
                    payment_status=o.payment_status,
                    total_amount=o.total_amount,
                    remaining_amount=o.remaining_amount,
                    created_at=o.created_at,
                )
                for o in active_purchases
            ],
        )
