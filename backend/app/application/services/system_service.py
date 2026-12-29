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
                name="Catálogo e Inventario",
                description=(
                    "Productos con doble costo comparativo, margen automático, redondeo y Kardex."
                ),
                route="/catalogo",
                status="Activo",
            ),
            ModuleSummaryDto(
                key="purchases",
                name="Compras y Proveedores",
                description=(
                    "Órdenes de compra, recepción con alta de stock y pagos imputados a gastos."
                ),
                route="/compras",
                status="Activo",
            ),
            ModuleSummaryDto(
                key="sales",
                name="Ventas y Cuenta Corriente",
                description=(
                    "Facturación comercial/ARCA, entregas con descuento de stock y saldos."
                ),
                route="/ventas",
                status="Activo",
            ),
            ModuleSummaryDto(
                key="contacts-accounts",
                name="Contactos y Ctas. Ctes.",
                description=(
                    "Directorio 360°, extractos imprimibles, cobros/pagos FIFO y devoluciones."
                ),
                route="/contactos",
                status="Activo",
            ),
            ModuleSummaryDto(
                key="promotions",
                name="Promociones y Ofertas",
                description=(
                    "Precios temporales automáticos, ofertas por bulto, MxN y descuento por monto."
                ),
                route="/promociones",
                status="Activo",
            ),
            ModuleSummaryDto(
                key="cash-expenses",
                name="Tesorería, Cajas y Gastos",
                description=(
                    "Efectivo, billeteras digitales y bancos, gastos por categoría y arqueo."
                ),
                route="/cajas",
                status="Activo",
            ),
            ModuleSummaryDto(
                key="reports",
                name="Informes Gerenciales",
                description=(
                    "Estado de resultados real, márgenes %, flujo monetario, valuación y rankings."
                ),
                route="/informes",
                status="Activo",
            ),
            ModuleSummaryDto(
                key="settings",
                name="Ajustes y Comprobantes",
                description=(
                    "Apariencia, diseñador de facturas, reglas comerciales, ARCA, equipo y backup."
                ),
                route="/ajustes",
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
