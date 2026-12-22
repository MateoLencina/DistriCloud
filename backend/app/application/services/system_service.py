"""Caso de uso / Servicio de Aplicación para consulta de estado y arquitectura modular."""

from app.application.dtos.system_dto import ModuleSummaryDto, SystemOverviewDto


class SystemStatusService:
    """Provee metadatos del sistema y el catálogo de módulos diferenciados del ERP."""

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
                    "Productos con costo, margen, precio de venta, promos por bulto y Kardex."
                ),
                status="planned-iteration-1",
            ),
            ModuleSummaryDto(
                key="purchases",
                name="Pedidos de Compra",
                description=(
                    "Compras a proveedores: Confirmado -> Entregado suma stock, pagos restan Caja."
                ),
                status="planned-iteration-2",
            ),
            ModuleSummaryDto(
                key="sales",
                name="Pedidos de Venta y Cta. Cte.",
                description=(
                    "Ventas a kioscos: Confirmado -> Entregado resta stock, cobros y cta. cte."
                ),
                status="planned-iteration-2",
            ),
            ModuleSummaryDto(
                key="cash-expenses",
                name="Cajas y Gastos",
                description=(
                    "Arqueo en efectivo y cuentas digitales, gastos operativos y transferencias."
                ),
                status="planned-iteration-2-3",
            ),
            ModuleSummaryDto(
                key="reports",
                name="Informes Gerenciales",
                description=(
                    "Deudas en cuenta corriente, ganancia neta real, valorización y rankings."
                ),
                status="planned-iteration-3",
            ),
        ]
        return SystemOverviewDto(
            app_name=self._app_name,
            version=self._version,
            environment=self._environment,
            cloud_ready=True,
            modules=modules,
        )
