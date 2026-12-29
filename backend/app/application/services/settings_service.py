"""Casos de uso de Ajustes Generales, Backup Integral (.zip) y Auditoría (#38)."""

import io
import zipfile
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from app.application.dtos.settings_dto import (
    AuditEventDto,
    InvoiceDesignDto,
    SystemSettingsResponseDto,
    UpdateSystemSettingsDto,
)
from app.application.interfaces.cash_repository import (
    CashAccountRepository,
    CashMovementRepository,
    ExpenseCategoryRepository,
)
from app.application.interfaces.catalog_repository import (
    CategoryRepository,
    ProductRepository,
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
from app.application.interfaces.user_repository import UserRepository
from app.application.services.product_tabular_io import write_xlsx_bytes
from app.domain.entities.catalog import quantize_money
from app.domain.entities.settings import SystemSettings
from app.domain.enums import OrderDeliveryStatus
from app.domain.exceptions import NotFoundError


class SettingsService:
    """Orquesta la configuración global, exportación de respaldos (.zip) y auditoría."""

    def __init__(
        self,
        settings_repo: SystemSettingsRepository,
        user_repo: UserRepository,
        category_repo: CategoryRepository,
        product_repo: ProductRepository,
        customer_repo: CustomerRepository,
        sale_order_repo: SaleOrderRepository,
        supplier_repo: SupplierRepository,
        purchase_order_repo: PurchaseOrderRepository,
        cash_account_repo: CashAccountRepository,
        expense_category_repo: ExpenseCategoryRepository,
        cash_movement_repo: CashMovementRepository,
    ) -> None:
        self._settings_repo = settings_repo
        self._user_repo = user_repo
        self._category_repo = category_repo
        self._product_repo = product_repo
        self._customer_repo = customer_repo
        self._sale_order_repo = sale_order_repo
        self._supplier_repo = supplier_repo
        self._purchase_order_repo = purchase_order_repo
        self._cash_account_repo = cash_account_repo
        self._expense_category_repo = expense_category_repo
        self._cash_movement_repo = cash_movement_repo

    def get_settings(self) -> SystemSettingsResponseDto:
        existing = self._settings_repo.get_singleton()
        if existing is None:
            existing = self._settings_repo.save(SystemSettings())
        return SystemSettingsResponseDto.from_entity(existing)

    def update_settings(self, dto: UpdateSystemSettingsDto) -> SystemSettingsResponseDto:
        if dto.default_cash_account_id is not None:
            acc = self._cash_account_repo.get_by_id(dto.default_cash_account_id)
            if acc is None:
                raise NotFoundError("La cuenta de caja predeterminada seleccionada no existe.")

        current = self._settings_repo.get_singleton() or SystemSettings()
        current.update(
            company_name=dto.company_name,
            company_phone=dto.company_phone,
            company_address=dto.company_address,
            company_email=dto.company_email,
            default_margin_percent=dto.default_margin_percent,
            price_rounding_step=dto.price_rounding_step,
            allow_negative_stock_delivery=dto.allow_negative_stock_delivery,
            default_min_stock_alert=dto.default_min_stock_alert,
            default_order_initial_status=dto.default_order_initial_status,
            sale_order_prefix=dto.sale_order_prefix,
            purchase_order_prefix=dto.purchase_order_prefix,
            hide_cancelled_orders_by_default=dto.hide_cancelled_orders_by_default,
            show_order_margin_preview=dto.show_order_margin_preview,
            default_cash_account_id=dto.default_cash_account_id,
            invoice_design=dto.invoice_design.to_entity() if dto.invoice_design else None,
        )
        saved = self._settings_repo.save(current)
        return SystemSettingsResponseDto.from_entity(saved)

    def update_invoice_design(self, dto: InvoiceDesignDto) -> SystemSettingsResponseDto:
        current = self._settings_repo.get_singleton() or SystemSettings()
        current.update_invoice_design(dto.to_entity())
        saved = self._settings_repo.save(current)
        return SystemSettingsResponseDto.from_entity(saved)

    def list_audit_events(self, limit: int = 40) -> list[AuditEventDto]:
        users_by_id = {u.id: u.full_name for u in self._user_repo.list_all()}
        customers_by_id = {c.id: c.name for c in self._customer_repo.list_all()}
        suppliers_by_id = {s.id: s.name for s in self._supplier_repo.list_all()}
        accounts_by_id = {a.id: a.name for a in self._cash_account_repo.list_all()}

        events: list[AuditEventDto] = []

        for sale in self._sale_order_repo.list_all()[:25]:
            cust_name = customers_by_id.get(sale.customer_id, "Cliente")
            events.append(
                AuditEventDto(
                    occurred_at=sale.delivered_at or sale.created_at,
                    category="SALE",
                    title=f"Pedido de Venta {sale.order_number} ({sale.delivery_status.value})",
                    detail=f"{cust_name} • Total ${sale.total_amount}",
                    actor_name=users_by_id.get(sale.created_by_id, "Usuario"),
                )
            )

        for purchase in self._purchase_order_repo.list_all()[:25]:
            sup_name = suppliers_by_id.get(purchase.supplier_id, "Proveedor")
            events.append(
                AuditEventDto(
                    occurred_at=purchase.delivered_at or purchase.created_at,
                    category="PURCHASE",
                    title=(
                        f"Pedido de Compra {purchase.order_number} "
                        f"({purchase.delivery_status.value})"
                    ),
                    detail=f"{sup_name} • Total ${purchase.total_amount}",
                    actor_name=users_by_id.get(purchase.created_by_id, "Usuario"),
                )
            )

        for mov in self._cash_movement_repo.list_all()[:25]:
            acc_name = accounts_by_id.get(mov.cash_account_id, "Caja")
            sign = "+" if mov.movement_type.is_inflow else "-"
            events.append(
                AuditEventDto(
                    occurred_at=mov.occurred_at,
                    category="CASH",
                    title=f"Movimiento en {acc_name} ({sign}${mov.amount})",
                    detail=mov.description or mov.movement_type.value,
                    actor_name=users_by_id.get(mov.created_by_id, "Usuario"),
                )
            )

        events.sort(key=lambda e: e.occurred_at, reverse=True)
        return events[: max(1, min(limit, 100))]

    def export_full_backup_zip(self) -> tuple[bytes, str]:
        """Genera un archivo .zip con planillas Excel (.xlsx) de todos los módulos del negocio."""
        categories_map = {c.id: c.name for c in self._category_repo.list_all()}
        products = self._product_repo.list_all()
        customers = self._customer_repo.list_all()
        suppliers = self._supplier_repo.list_all()
        sales = self._sale_order_repo.list_all()
        purchases = self._purchase_order_repo.list_all()
        accounts = self._cash_account_repo.list_all()
        exp_cats = {c.id: c.name for c in self._expense_category_repo.list_all()}
        movements = self._cash_movement_repo.list_all()

        # 1. Productos y Stock
        prod_xlsx = write_xlsx_bytes(
            [
                "Código",
                "Nombre",
                "Categoría",
                "Stock Actual",
                "Costo 1",
                "Costo 2",
                "Margen %",
                "Precio Venta",
                "IVA %",
            ],
            [
                [
                    p.code,
                    p.name,
                    categories_map.get(p.category_id, "Sin categoría")
                    if p.category_id
                    else "Sin categoría",
                    p.current_stock,
                    p.cost_price_1,
                    p.cost_price_2 if p.cost_price_2 is not None else "",
                    p.margin_percent,
                    p.sale_price if p.sale_price is not None else Decimal("0.00"),
                    p.vat_rate,
                ]
                for p in products
            ],
        )

        # 2. Clientes y Cuentas Corrientes
        cust_balances: dict[UUID, Decimal] = {}
        for order in sales:
            if order.delivery_status != OrderDeliveryStatus.CANCELLED:
                prev = cust_balances.get(order.customer_id, Decimal("0.00"))
                cust_balances[order.customer_id] = quantize_money(prev + order.remaining_amount)

        cust_xlsx = write_xlsx_bytes(
            [
                "Nombre",
                "CUIT/CUIL/DNI",
                "Condición IVA",
                "Ciudad",
                "Teléfono",
                "Dirección",
                "Email",
                "Saldo Deudor",
            ],
            [
                [
                    c.name,
                    c.tax_id or "",
                    c.tax_condition.value if c.tax_condition else "",
                    c.city or "",
                    c.phone or "",
                    c.address or "",
                    c.email or "",
                    cust_balances.get(c.id, Decimal("0.00")),
                ]
                for c in customers
            ],
            sheet_name="Clientes",
        )

        # 3. Proveedores
        sup_xlsx = write_xlsx_bytes(
            ["Proveedor", "CUIT", "Condición IVA", "Ciudad"],
            [
                [
                    s.name,
                    s.tax_id or "",
                    s.tax_condition.value if s.tax_condition else "",
                    s.city or "",
                ]
                for s in suppliers
            ],
            sheet_name="Proveedores",
        )

        # 4. Pedidos de Venta y Compra
        cust_names = {c.id: c.name for c in customers}
        sup_names = {s.id: s.name for s in suppliers}
        orders_rows: list[list[str | int | Decimal]] = []
        for s_ord in sales:
            orders_rows.append(
                [
                    "VENTA",
                    s_ord.order_number,
                    s_ord.created_at.strftime("%Y-%m-%d %H:%M"),
                    cust_names.get(s_ord.customer_id, "Cliente"),
                    s_ord.delivery_status.value,
                    s_ord.total_amount,
                    s_ord.paid_amount,
                    s_ord.remaining_amount,
                    s_ord.cae or "",
                ]
            )
        for p_ord in purchases:
            orders_rows.append(
                [
                    "COMPRA",
                    p_ord.order_number,
                    p_ord.created_at.strftime("%Y-%m-%d %H:%M"),
                    sup_names.get(p_ord.supplier_id, "Proveedor"),
                    p_ord.delivery_status.value,
                    p_ord.total_amount,
                    p_ord.paid_amount,
                    p_ord.remaining_amount,
                    "",
                ]
            )
        orders_xlsx = write_xlsx_bytes(
            ["Tipo", "Número", "Fecha", "Contraparte", "Estado", "Total", "Pagado", "Saldo", "CAE"],
            orders_rows,
        )

        # 5. Cajas y Libro Diario
        acc_names = {a.id: a.name for a in accounts}
        cash_xlsx = write_xlsx_bytes(
            [
                "Fecha",
                "Cuenta",
                "Tipo",
                "Categoría Gasto",
                "Detalle",
                "Importe",
                "Saldo Resultante",
            ],
            [
                [
                    m.occurred_at.strftime("%Y-%m-%d %H:%M"),
                    acc_names.get(m.cash_account_id, "Cuenta"),
                    m.movement_type.value,
                    exp_cats.get(m.expense_category_id, "") if m.expense_category_id else "",
                    m.description or "",
                    m.amount if m.movement_type.is_inflow else -m.amount,
                    m.resulting_balance,
                ]
                for m in movements
            ],
        )

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("01_productos_y_stock.xlsx", prod_xlsx)
            zf.writestr("02_clientes_y_cuentas_corrientes.xlsx", cust_xlsx)
            zf.writestr("03_proveedores.xlsx", sup_xlsx)
            zf.writestr("04_pedidos_venta_y_compra.xlsx", orders_xlsx)
            zf.writestr("05_cajas_y_libro_diario.xlsx", cash_xlsx)

        today = datetime.now(UTC).strftime("%Y%m%d")
        return buf.getvalue(), f"respaldo_districloud_{today}.zip"
