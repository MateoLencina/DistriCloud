"""Caso de uso / Servicio de Aplicación para consulta de estado y navegación modular."""

from app.application.dtos.system_dto import ModuleSummaryDto, SystemOverviewDto


class SystemStatusService:
    """Provee metadatos del sistema y el catálogo de módulos interactivos del ERP."""

    def __init__(self, app_name: str, version: str, environment: str) -> None:
        self._app_name = app_name
        self._version = version
        self._environment = environment

    def get_overview(self) -> SystemOverviewDto:
        modules = [
            ModuleSummaryDto(
                key="catalog-stock",
                name="Catálogo y Stock",
                description=(
                    "Productos con doble costo comparativo, margen automático, redondeo y Kardex."
                ),
                route="/catalogo",
                status="Activo",
            ),
            ModuleSummaryDto(
                key="purchases",
                name="Pedidos de Compra",
                description=(
                    "Compras a proveedores: Confirmado -> Entregado suma stock, pagos restan Caja."
                ),
                route="/compras",
                status="Activo",
            ),
            ModuleSummaryDto(
                key="sales",
                name="Pedidos de Venta y Cta. Cte.",
                description=(
                    "Ventas a kioscos: Confirmado -> Entregado resta stock, cobros y cta. cte."
                ),
                route="/ventas",
                status="Activo",
            ),
            ModuleSummaryDto(
                key="cash-expenses",
                name="Cajas y Gastos",
                description=(
                    "Efectivo y cuentas MP renombrables, categorías de gastos y transferencias."
                ),
                route="/cajas",
                status="Activo",
            ),
            ModuleSummaryDto(
                key="reports",
                name="Informes Gerenciales",
                description=(
                    "Ganancia neta real, cuentas corrientes, flujo de cajas, stock y rankings."
                ),
                route="/informes",
                status="Activo",
            ),
        ]
        return SystemOverviewDto(
            app_name=self._app_name,
            version=self._version,
            environment=self._environment,
            cloud_ready=True,
            modules=modules,
        )
