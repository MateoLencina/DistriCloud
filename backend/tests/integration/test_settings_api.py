"""Pruebas end-to-end para Ajustes, Perfil, Backup (.zip) y DELETE de Pedidos (#38)."""

import io
import zipfile
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.infrastructure.db.models  # noqa: F401
from app.application.services.auth_service import AuthService
from app.core.config import get_settings
from app.infrastructure.db.base import Base
from app.infrastructure.db.session import get_db_session
from app.infrastructure.repositories.sqlalchemy_user_repository import SqlAlchemyUserRepository
from app.infrastructure.security.argon2_hasher import Argon2PasswordHasher
from app.infrastructure.security.jwt_token_provider import JwtTokenProvider
from app.main import create_app


@pytest.fixture
def settings_client() -> Generator[tuple[TestClient, dict[str, str]]]:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=test_engine)
    testing_session_local = sessionmaker(bind=test_engine, expire_on_commit=False)

    cfg = get_settings()
    seed_session = testing_session_local()
    AuthService(
        user_repo=SqlAlchemyUserRepository(seed_session),
        password_hasher=Argon2PasswordHasher(),
        token_provider=JwtTokenProvider(secret_key=cfg.jwt_secret_key),
    ).ensure_initial_admin(
        email="admin@districloud.com",
        password="AdminPassword123!",
        full_name="Mateo Admin",
    )
    seed_session.close()

    app = create_app()

    def override_get_db() -> Generator[Session]:
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db_session] = override_get_db
    with TestClient(app) as client:
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@districloud.com", "password": "AdminPassword123!"},
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        yield client, headers


def test_settings_profile_backup_and_delete_orders_without_reverting_stock(
    settings_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = settings_client

    # 1. Leer y actualizar Ajustes generales (prefijos PV-/PC-, bloqueo de stock negativo, redondeo)
    get_cfg = client.get("/api/v1/settings", headers=headers)
    assert get_cfg.status_code == 200
    assert get_cfg.json()["company_name"] == "DistriCloud"

    acc_main = client.post(
        "/api/v1/cash-accounts",
        headers=headers,
        json={"name": "Caja Efectivo", "account_type": "CASH"},
    ).json()
    acc_sec = client.post(
        "/api/v1/cash-accounts",
        headers=headers,
        json={"name": "Billetera MP", "account_type": "DIGITAL_WALLET"},
    ).json()
    default_acc_id = acc_main["id"]

    put_cfg = client.put(
        "/api/v1/settings",
        headers=headers,
        json={
            "company_name": "Distribuidora Lencina",
            "company_phone": "3442-123456",
            "company_address": "Concepción del Uruguay",
            "company_email": "contacto@distrilencina.com",
            "default_margin_percent": "35.00",
            "price_rounding_step": 50,
            "allow_negative_stock_delivery": False,
            "default_min_stock_alert": 3,
            "default_order_initial_status": "CONFIRMED",
            "sale_order_prefix": "PV-",
            "purchase_order_prefix": "PC-",
            "hide_cancelled_orders_by_default": True,
            "show_order_margin_preview": False,
            "default_cash_account_id": default_acc_id,
        },
    )
    assert put_cfg.status_code == 200
    assert put_cfg.json()["sale_order_prefix"] == "PV-"
    assert put_cfg.json()["price_rounding_step"] == 50
    assert put_cfg.json()["show_order_margin_preview"] is False

    # 2. Crear producto con stock 10, compra PC-00001 (+5 -> 15) y venta PV-00001 (-4 -> 11)
    prod = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "name": "Yerba 500g",
            "initial_stock": 10,
            "cost_price_1": "1000.00",
            "sale_price": "1400.00",
        },
    ).json()
    sup = client.post("/api/v1/suppliers", headers=headers, json={"name": "Molinos"}).json()
    cust = client.post("/api/v1/customers", headers=headers, json={"name": "Kiosco Norte"}).json()

    p_ord = client.post(
        "/api/v1/purchase-orders",
        headers=headers,
        json={
            "supplier_id": sup["id"],
            "initial_status": "CONFIRMED",
            "lines": [{"product_id": prod["id"], "quantity": 5, "unit_cost": "1000.00"}],
        },
    ).json()
    def current_stock() -> int:
        return int(
            client.get(f"/api/v1/products/{prod['id']}", headers=headers).json()["current_stock"]
        )

    assert p_ord["order_number"] == "PC-00001"
    client.post(f"/api/v1/purchase-orders/{p_ord['id']}/deliver", headers=headers)
    assert current_stock() == 15

    # Con allow_negative_stock_delivery=False, intentar entregar 20 unidades falla con 422
    big_sale = client.post(
        "/api/v1/sale-orders",
        headers=headers,
        json={
            "customer_id": cust["id"],
            "initial_status": "CONFIRMED",
            "lines": [{"product_id": prod["id"], "quantity": 20, "unit_price": "1400.00"}],
        },
    ).json()
    assert big_sale["order_number"] == "PV-00001"
    blocked_deliv = client.post(f"/api/v1/sale-orders/{big_sale['id']}/deliver", headers=headers)
    assert blocked_deliv.status_code == 422

    # Eliminar pedido confirmado PV-00001 -> se borra y el stock sigue en 15
    del_confirmed = client.delete(f"/api/v1/sale-orders/{big_sale['id']}", headers=headers)
    assert del_confirmed.status_code == 204
    assert current_stock() == 15

    # Crear venta de 4 unidades, entregarla (stock 15 -> 11), cobrarla y luego ELIMINARLA:
    # el stock NO se devuelve (queda en 11) y el saldo de caja tampoco se altera!
    ok_sale = client.post(
        "/api/v1/sale-orders",
        headers=headers,
        json={
            "customer_id": cust["id"],
            "initial_status": "CONFIRMED",
            "lines": [{"product_id": prod["id"], "quantity": 4, "unit_price": "1400.00"}],
        },
    ).json()
    client.post(f"/api/v1/sale-orders/{ok_sale['id']}/deliver", headers=headers)
    client.post(
        f"/api/v1/sale-orders/{ok_sale['id']}/payments",
        headers=headers,
        json={"cash_account_id": default_acc_id, "amount": "5600.00"},
    )
    assert current_stock() == 11

    del_delivered = client.delete(f"/api/v1/sale-orders/{ok_sale['id']}", headers=headers)
    assert del_delivered.status_code == 204
    assert current_stock() == 11

    # Eliminar también el pedido de compra entregado PC-00001 -> stock sigue en 11
    del_p = client.delete(f"/api/v1/purchase-orders/{p_ord['id']}", headers=headers)
    assert del_p.status_code == 204
    assert current_stock() == 11

    # 3. Auditoría y Backup integral .zip
    audit_resp = client.get("/api/v1/settings/audit-events", headers=headers)
    assert audit_resp.status_code == 200
    assert len(audit_resp.json()) >= 1

    backup_resp = client.get("/api/v1/settings/backup", headers=headers)
    assert backup_resp.status_code == 200
    assert backup_resp.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(backup_resp.content), "r") as zf:
        assert len(zf.namelist()) == 5

    # 4. Mi Perfil: editar propio nombre y cambiar contraseña + gestión de cuentas/usuarios
    me_upd = client.put("/api/v1/auth/me", headers=headers, json={"full_name": "Mateo Lencina"})
    assert me_upd.status_code == 200
    assert me_upd.json()["full_name"] == "Mateo Lencina"

    pwd_upd = client.put(
        "/api/v1/auth/me/password",
        headers=headers,
        json={"current_password": "AdminPassword123!", "new_password": "NewSecurePassword123!"},
    )
    assert pwd_upd.status_code == 200

    # Archivar una cuenta de caja funciona libremente conservando su estado inactivo
    toggle_acc = client.patch(
        f"/api/v1/cash-accounts/{acc_sec['id']}/status",
        headers=headers,
        json={"is_active": False},
    )
    assert toggle_acc.status_code == 200
    assert toggle_acc.json()["is_active"] is False

    # 5. Diseñador de Facturas y Comprobantes (#40, #62): plantillas, logo, formato y columnas
    assert get_cfg.json()["invoice_design"]["template_preset"] == "MINIMAL_PAPER"

    design_payload = {
        "template_preset": "MODERN_BRAND",
        "logo_data_url": (
            "data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciLz4="
        ),
        "logo_size": "LARGE",
        "header_alignment": "CENTER",
        "accent_color": "#0F766E",
        "font_scale": "COMPACT",
        "table_border_style": "FULL_GRID",
        "paper_format": "A5",
        "show_party_details": True,
        "show_account_balance": True,
        "show_signature_box": True,
        "show_payment_details": True,
        "payment_details_text": "Alias: distri.lencina | Banco Nación",
        "show_notes": True,
        "show_footer_legend": True,
        "footer_legend_text": "Revisar mercadería al recibir.",
        "sale_columns": {
            "show_code": True,
            "show_quantity": True,
            "show_description": True,
            "show_unit_price": True,
            "show_discount": False,
            "show_vat": False,
            "show_subtotal": True,
        },
        "purchase_columns": {
            "show_code": False,
            "show_quantity": True,
            "show_description": True,
            "show_unit_price": True,
            "show_discount": False,
            "show_vat": False,
            "show_subtotal": True,
        },
    }
    put_design = client.put(
        "/api/v1/settings/invoice-design",
        headers=headers,
        json=design_payload,
    )
    assert put_design.status_code == 200
    saved_design = put_design.json()["invoice_design"]
    assert saved_design["template_preset"] == "MODERN_BRAND"
    assert saved_design["accent_color"] == "#0f766e"
    assert saved_design["paper_format"] == "A5"
    assert saved_design["sale_columns"]["show_discount"] is False
    assert saved_design["purchase_columns"]["show_code"] is False

    # Validación de regla de negocio: no permite dejar 0 columnas visibles ni logo inválido
    invalid_cols = {
        **design_payload,
        "sale_columns": {
            "show_code": False,
            "show_quantity": False,
            "show_description": False,
            "show_unit_price": False,
            "show_discount": False,
            "show_vat": False,
            "show_subtotal": False,
        },
    }
    bad_resp = client.put(
        "/api/v1/settings/invoice-design",
        headers=headers,
        json=invalid_cols,
    )
    assert bad_resp.status_code == 422
