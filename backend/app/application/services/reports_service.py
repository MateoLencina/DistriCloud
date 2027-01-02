"""Servicio de Aplicación para Informes Gerenciales y Tableros de Decisión (HU-07)."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from app.application.dtos.reports_dto import (
    AccountsBalanceSummaryDto,
    CashAccountBalanceDto,
    CashFlowSummaryDto,
    CustomerDebtItemDto,
    CustomerRankingItemDto,
    ExpenseByCategoryDto,
    ManagementReportDto,
    ProductRankingItemDto,
    ProfitSummaryDto,
    RankingsSummaryDto,
    StockAlertItemDto,
    StockValuationDto,
    SupplierDebtItemDto,
)
from app.application.interfaces.cash_repository import (
    CashAccountRepository,
    CashMovementRepository,
    ExpenseCategoryRepository,
)
from app.application.interfaces.catalog_repository import ProductRepository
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
from app.domain.entities.promotions import ARGENTINA_TZ
from app.domain.entities.sales import SaleOrder
from app.domain.enums import CashMovementType, OrderDeliveryStatus
from app.domain.exceptions import BusinessRuleViolationError


def _in_date_range(moment: datetime, start_date: date | None, end_date: date | None) -> bool:
    day = moment.astimezone(ARGENTINA_TZ).date()
    if start_date is not None and day < start_date:
        return False
    if end_date is not None and day > end_date:
        return False
    return True


def _percent_ratio(numerator: Decimal, denominator: Decimal) -> Decimal:
    if denominator <= Decimal("0.00"):
        return Decimal("0.00")
    return quantize_money((numerator / denominator) * Decimal("100"))


class ReportsService:
    """Consolida métricas contables y comerciales sin afectar el rendimiento operativo."""

    def __init__(
        self,
        product_repo: ProductRepository,
        customer_repo: CustomerRepository,
        sale_order_repo: SaleOrderRepository,
        supplier_repo: SupplierRepository,
        purchase_order_repo: PurchaseOrderRepository,
        cash_account_repo: CashAccountRepository,
        expense_category_repo: ExpenseCategoryRepository,
        cash_movement_repo: CashMovementRepository,
        settings_repo: SystemSettingsRepository | None = None,
    ) -> None:
        self._product_repo = product_repo
        self._customer_repo = customer_repo
        self._sale_order_repo = sale_order_repo
        self._supplier_repo = supplier_repo
        self._purchase_order_repo = purchase_order_repo
        self._cash_account_repo = cash_account_repo
        self._expense_category_repo = expense_category_repo
        self._cash_movement_repo = cash_movement_repo
        self._settings_repo = settings_repo

    def get_management_report(
        self,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> ManagementReportDto:
        if start_date is not None and end_date is not None and start_date > end_date:
            raise BusinessRuleViolationError(
                "La fecha 'Desde' no puede ser posterior a la fecha 'Hasta'."
            )

        products = self._product_repo.list_all()
        customers = self._customer_repo.list_all()
        suppliers = self._supplier_repo.list_all()
        all_sales = self._sale_order_repo.list_all()
        all_purchases = self._purchase_order_repo.list_all()
        accounts = self._cash_account_repo.list_all()
        expense_cats = {c.id: c.name for c in self._expense_category_repo.list_all()}
        movements = self._cash_movement_repo.list_all()

        # Filtrar ventas entregadas y movimientos monetarios usando fecha de entrega (#62)
        sales_by_id = {o.id: o for o in all_sales}
        delivered_sales_in_period = [
            order
            for order in all_sales
            if order.delivery_status == OrderDeliveryStatus.DELIVERED
            and _in_date_range(order.delivered_at or order.created_at, start_date, end_date)
        ]

        movements_in_period = []
        for m in movements:
            effective_moment = m.occurred_at
            if (
                m.movement_type == CashMovementType.CUSTOMER_PAYMENT
                and m.sale_order_id is not None
            ):
                linked_sale = sales_by_id.get(m.sale_order_id)
                if linked_sale is not None:
                    if linked_sale.delivery_status != OrderDeliveryStatus.DELIVERED:
                        continue
                    if (
                        linked_sale.delivered_at is not None
                        and m.occurred_at < linked_sale.delivered_at
                    ):
                        effective_moment = linked_sale.delivered_at
            if _in_date_range(effective_moment, start_date, end_date):
                movements_in_period.append(m)

        profit = self._compute_profit_summary(
            delivered_sales_in_period, movements_in_period, expense_cats
        )
        credit_balances = self._compute_credit_balances(
            customers={c.id: c.name for c in customers},
            suppliers={s.id: s.name for s in suppliers},
            all_sales=all_sales,
            all_purchases=all_purchases,
        )
        cash_flow = self._compute_cash_flow(accounts, movements_in_period)
        stock_valuation = self._compute_stock_valuation(products)
        rankings = self._compute_rankings(
            delivered_sales=delivered_sales_in_period,
            products_info={p.id: (p.code, p.name) for p in products},
            customers_info={c.id: c.name for c in customers},
        )

        return ManagementReportDto(
            start_date=start_date,
            end_date=end_date,
            profit=profit,
            credit_balances=credit_balances,
            cash_flow=cash_flow,
            stock_valuation=stock_valuation,
            rankings=rankings,
        )

    def _compute_profit_summary(
        self,
        delivered_sales: list[SaleOrder],
        movements_in_period: list,
        expense_cats: dict[UUID, str],
    ) -> ProfitSummaryDto:
        revenue = quantize_money(
            sum((o.total_amount for o in delivered_sales), Decimal("0.00"))
        )
        cogs = quantize_money(
            sum((o.total_cost_snapshot for o in delivered_sales), Decimal("0.00"))
        )
        gross_profit = quantize_money(revenue - cogs)

        expenses_totals: dict[str, Decimal] = {}
        operating_expenses = Decimal("0.00")
        for mov in movements_in_period:
            if mov.movement_type == CashMovementType.OPERATING_EXPENSE:
                operating_expenses = quantize_money(operating_expenses + mov.amount)
                cat_label = (
                    expense_cats.get(mov.expense_category_id, "Sin categoría")
                    if mov.expense_category_id is not None
                    else "Sin categoría"
                )
                expenses_totals[cat_label] = quantize_money(
                    expenses_totals.get(cat_label, Decimal("0.00")) + mov.amount
                )

        by_cat = sorted(
            [
                ExpenseByCategoryDto(category_name=name, total_amount=amt)
                for name, amt in expenses_totals.items()
            ],
            key=lambda item: item.total_amount,
            reverse=True,
        )
        net_profit = quantize_money(gross_profit - operating_expenses)
        gross_markup_pct = _percent_ratio(gross_profit, cogs)
        gross_margin_pct = _percent_ratio(gross_profit, revenue)
        net_profit_pct = _percent_ratio(net_profit, revenue)

        return ProfitSummaryDto(
            delivered_orders_count=len(delivered_sales),
            delivered_sales_revenue=revenue,
            cost_of_goods_sold=cogs,
            gross_profit=gross_profit,
            gross_markup_percent=gross_markup_pct,
            gross_margin_percent=gross_margin_pct,
            operating_expenses=operating_expenses,
            net_profit=net_profit,
            net_profit_percent=net_profit_pct,
            expenses_by_category=by_cat,
        )

    def _compute_credit_balances(
        self,
        customers: dict[UUID, str],
        suppliers: dict[UUID, str],
        all_sales: list[SaleOrder],
        all_purchases: list,
    ) -> AccountsBalanceSummaryDto:
        cust_agg: dict[UUID, tuple[int, Decimal]] = {}
        for order in all_sales:
            if (
                order.delivery_status != OrderDeliveryStatus.CANCELLED
                and order.remaining_amount > Decimal("0.00")
            ):
                cnt, amt = cust_agg.get(order.customer_id, (0, Decimal("0.00")))
                cust_agg[order.customer_id] = (
                    cnt + 1,
                    quantize_money(amt + order.remaining_amount),
                )

        debtor_customers = sorted(
            [
                CustomerDebtItemDto(
                    customer_id=cid,
                    customer_name=customers.get(cid, "Cliente"),
                    pending_orders_count=cnt,
                    pending_balance=amt,
                )
                for cid, (cnt, amt) in cust_agg.items()
            ],
            key=lambda item: item.pending_balance,
            reverse=True,
        )

        sup_agg: dict[UUID, tuple[int, Decimal]] = {}
        for p_order in all_purchases:
            if (
                p_order.delivery_status != OrderDeliveryStatus.CANCELLED
                and p_order.remaining_amount > Decimal("0.00")
            ):
                cnt, amt = sup_agg.get(p_order.supplier_id, (0, Decimal("0.00")))
                sup_agg[p_order.supplier_id] = (
                    cnt + 1,
                    quantize_money(amt + p_order.remaining_amount),
                )

        creditor_suppliers = sorted(
            [
                SupplierDebtItemDto(
                    supplier_id=sid,
                    supplier_name=suppliers.get(sid, "Proveedor"),
                    pending_orders_count=cnt,
                    pending_balance=amt,
                )
                for sid, (cnt, amt) in sup_agg.items()
            ],
            key=lambda item: item.pending_balance,
            reverse=True,
        )

        total_rec = quantize_money(
            sum((d.pending_balance for d in debtor_customers), Decimal("0.00"))
        )
        total_pay = quantize_money(
            sum((s.pending_balance for s in creditor_suppliers), Decimal("0.00"))
        )

        return AccountsBalanceSummaryDto(
            total_receivable_from_customers=total_rec,
            total_payable_to_suppliers=total_pay,
            net_credit_position=quantize_money(total_rec - total_pay),
            debtor_customers=debtor_customers,
            creditor_suppliers=creditor_suppliers,
        )

    def _compute_cash_flow(
        self, accounts: list, movements_in_period: list
    ) -> CashFlowSummaryDto:
        total_balance = quantize_money(
            sum((a.current_balance for a in accounts), Decimal("0.00"))
        )
        # Excluimos transferencias internas propias para no duplicar ingresos/egresos reales
        real_inflow_types = (
            CashMovementType.CUSTOMER_PAYMENT,
            CashMovementType.SUPPLIER_REFUND,
            CashMovementType.MANUAL_INCOME,
        )
        real_outflow_types = (
            CashMovementType.SUPPLIER_PAYMENT,
            CashMovementType.CUSTOMER_REFUND,
            CashMovementType.OPERATING_EXPENSE,
        )

        inflows = quantize_money(
            sum(
                (m.amount for m in movements_in_period if m.movement_type in real_inflow_types),
                Decimal("0.00"),
            )
        )
        outflows = quantize_money(
            sum(
                (
                    m.amount
                    for m in movements_in_period
                    if m.movement_type in real_outflow_types
                ),
                Decimal("0.00"),
            )
        )

        return CashFlowSummaryDto(
            total_cash_balance=total_balance,
            period_inflows=inflows,
            period_outflows=outflows,
            net_cash_flow=quantize_money(inflows - outflows),
            accounts=[
                CashAccountBalanceDto(
                    account_id=a.id,
                    name=a.name,
                    account_type=a.account_type,
                    current_balance=a.current_balance,
                )
                for a in accounts
            ],
        )

    def _compute_stock_valuation(self, products: list) -> StockValuationDto:
        total_units = 0
        val_cost = Decimal("0.00")
        val_sale = Decimal("0.00")
        alerts: list[StockAlertItemDto] = []
        min_alert = 0
        if self._settings_repo is not None:
            cfg = self._settings_repo.get_singleton()
            if cfg is not None:
                min_alert = cfg.default_min_stock_alert

        for prod in products:
            if not prod.is_active:
                continue
            if prod.current_stock > 0:
                total_units += prod.current_stock
                val_cost = quantize_money(
                    val_cost + prod.cost_price_1 * Decimal(prod.current_stock)
                )
                sale_unit = prod.sale_price if prod.sale_price is not None else Decimal("0.00")
                val_sale = quantize_money(val_sale + sale_unit * Decimal(prod.current_stock))
            if prod.current_stock <= min_alert:
                alert_type = "NEGATIVE_RECOUNT" if prod.current_stock < 0 else "OUT_OF_STOCK"
                alerts.append(
                    StockAlertItemDto(
                        product_id=prod.id,
                        code=prod.code,
                        name=prod.name,
                        current_stock=prod.current_stock,
                        alert_type=alert_type,
                    )
                )

        alerts.sort(key=lambda item: item.current_stock)
        potential_profit = quantize_money(val_sale - val_cost)
        return StockValuationDto(
            total_positive_units=total_units,
            valuation_at_cost=val_cost,
            valuation_at_sale_price=val_sale,
            potential_gross_profit=potential_profit,
            potential_margin_percent=_percent_ratio(potential_profit, val_sale),
            attention_products=alerts,
        )

    def _compute_rankings(
        self,
        delivered_sales: list[SaleOrder],
        products_info: dict[UUID, tuple[str, str]],
        customers_info: dict[UUID, str],
    ) -> RankingsSummaryDto:
        prod_stats: dict[UUID, tuple[int, Decimal, Decimal, Decimal]] = {}
        cust_stats: dict[UUID, tuple[int, Decimal]] = {}

        for order in delivered_sales:
            c_cnt, c_tot = cust_stats.get(order.customer_id, (0, Decimal("0.00")))
            cust_stats[order.customer_id] = (
                c_cnt + 1,
                quantize_money(c_tot + order.total_amount),
            )

            # Factor de prorrateo si el pedido tuvo descuento global o línea promocional
            regular_lines = [
                ln for ln in order.lines if not ln.is_promo_line and ln.product_id is not None
            ]
            regular_subtotal = quantize_money(
                sum((ln.line_total for ln in regular_lines), Decimal("0.00"))
            )
            ratio = (
                (order.total_amount / regular_subtotal)
                if regular_subtotal > Decimal("0.00")
                else Decimal("1")
            )
            for line in regular_lines:
                assert line.product_id is not None
                net_line_rev = quantize_money(line.line_total * ratio)
                line_cost = quantize_money(line.line_cost_total)
                line_profit = quantize_money(net_line_rev - line_cost)
                u_prev, rev_prev, cost_prev, prof_prev = prod_stats.get(
                    line.product_id,
                    (0, Decimal("0.00"), Decimal("0.00"), Decimal("0.00")),
                )
                prod_stats[line.product_id] = (
                    u_prev + line.quantity,
                    quantize_money(rev_prev + net_line_rev),
                    quantize_money(cost_prev + line_cost),
                    quantize_money(prof_prev + line_profit),
                )

        top_products = sorted(
            [
                ProductRankingItemDto(
                    product_id=pid,
                    product_code=products_info.get(pid, ("?", "Producto"))[0],
                    product_name=products_info.get(pid, ("?", "Producto"))[1],
                    units_sold=units,
                    net_revenue=rev,
                    estimated_gross_profit=prof,
                    profit_margin_percent=_percent_ratio(prof, rev),
                )
                for pid, (units, rev, _cost_tot, prof) in prod_stats.items()
            ],
            key=lambda item: (item.estimated_gross_profit, item.units_sold),
            reverse=True,
        )[:10]

        top_customers = sorted(
            [
                CustomerRankingItemDto(
                    customer_id=cid,
                    customer_name=customers_info.get(cid, "Cliente"),
                    delivered_orders_count=cnt,
                    total_purchased=tot,
                )
                for cid, (cnt, tot) in cust_stats.items()
            ],
            key=lambda item: item.total_purchased,
            reverse=True,
        )[:10]

        return RankingsSummaryDto(top_products=top_products, top_customers=top_customers)
