"""Pruebas unitarias del servicio de aplicación SystemStatusService."""

from app.application.services.system_service import SystemStatusService


def test_system_status_service_returns_differentiated_erp_modules() -> None:
    service = SystemStatusService(
        app_name="DistriCloud API",
        version="0.1.0",
        environment="test",
    )

    overview = service.get_overview()

    assert overview.app_name == "DistriCloud API"
    assert overview.cloud_ready is True
    keys = [module.key for module in overview.modules]
    assert "purchases" in keys
    assert "sales" in keys
    assert "contacts-accounts" in keys
    assert "promotions" in keys
    assert "catalog-stock" in keys
    assert "cash-expenses" in keys
    assert "reports" in keys
    assert "settings" in keys
    assert all(module.status == "Activo" for module in overview.modules)
    assert all(module.route.startswith("/") for module in overview.modules)
