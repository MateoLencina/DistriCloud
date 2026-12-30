"""Pruebas de integración HTTP end-to-end para /api/v1/suppliers y /purchase-orders (#15)."""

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
def purchase_client() -> Generator[tuple[TestClient, dict[str, str]]]:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=test_engine)
    testing_session_local = sessionmaker(bind=test_engine, expire_on_commit=False)

    settings = get_settings()
    seed_session = testing_session_local()
    AuthService(
        user_repo=SqlAlchemyUserRepository(seed_session),
        password_hasher=Argon2PasswordHasher(),
        token_provider=JwtTokenProvider(secret_key=settings.jwt_secret_key),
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


def test_suppliers_and_purchase_orders_end_to_end_with_batch_actions(
    purchase_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = purchase_client

    created_acc = client.post(
        "/api/v1/cash-accounts",
        headers=headers,
        json={"name": "Caja Compras", "account_type": "CASH"},
    ).json()
    caja_id = created_acc["id"]

    prod = client.post(
        "/api/v1/products",
        headers=headers,
        json={"name": "Papas Clásicas", "cost_price_1": "900.00"},
    ).json()

    sup_resp = client.post(
        "/api/v1/suppliers",
        headers=headers,
        json={"name": "PepsiCo Mayorista"},
    )
    assert sup_resp.status_code == 201
    supplier_id = sup_resp.json()["id"]

    # Crear 2 pedidos de compra correlativos (P00001 y P00002) en estado DRAFT
    o1 = client.post(
        "/api/v1/purchase-orders",
        headers=headers,
        json={
            "supplier_id": supplier_id,
            "lines": [{"product_id": prod["id"], "quantity": 10, "unit_cost": "1000.00"}],
            "update_product_costs": True,
        },
    ).json()
    o2 = client.post(
        "/api/v1/purchase-orders",
        headers=headers,
        json={
            "supplier_id": supplier_id,
            "lines": [{"product_id": prod["id"], "quantity": 5, "unit_cost": "1000.00"}],
            "update_product_costs": False,
        },
    ).json()
    assert o1["order_number"] == "P00001"
    assert o2["order_number"] == "P00002"
    assert o1["delivery_status"] == "DRAFT"

    # Editar P00002 en estado DRAFT (ej. cambiar cantidad a 8 y volverla a 5 en CONFIRMED)
    edit_p_draft = client.put(
        f"/api/v1/purchase-orders/{o2['id']}",
        headers=headers,
        json={
            "supplier_id": supplier_id,
            "lines": [{"product_id": prod["id"], "quantity": 8, "unit_cost": "1000.00"}],
        },
    )
    assert edit_p_draft.status_code == 200
    assert edit_p_draft.json()["total_amount"] == "8000.00"

    # Confirmar ambos en lote -> el stock sigue en 0
    conf_resp = client.post(
        "/api/v1/purchase-orders/batch/confirm",
        headers=headers,
        json={"order_ids": [o1["id"], o2["id"]]},
    )
    assert conf_resp.status_code == 200
    assert conf_resp.json()["processed_count"] == 2
    prod_before = client.get(f"/api/v1/products/{prod['id']}", headers=headers).json()
    assert prod_before["current_stock"] == 0

    # Editar P00002 en estado CONFIRMED -> permitido!
    edit_p_conf = client.put(
        f"/api/v1/purchase-orders/{o2['id']}",
        headers=headers,
        json={
            "supplier_id": supplier_id,
            "lines": [{"product_id": prod["id"], "quantity": 5, "unit_cost": "1000.00"}],
        },
    )
    assert edit_p_conf.status_code == 200
    assert edit_p_conf.json()["total_amount"] == "5000.00"

    # Entregar ambos en lote -> suma 10 + 5 = 15 unidades al stock
    deliv_resp = client.post(
        "/api/v1/purchase-orders/batch/deliver",
        headers=headers,
        json={"order_ids": [o1["id"], o2["id"]]},
    )
    assert deliv_resp.status_code == 200
    assert deliv_resp.json()["processed_count"] == 2

    # Una vez DELIVERED (Entregado), el pedido de compra NO se puede editar (422)
    blocked_p_edit = client.put(
        f"/api/v1/purchase-orders/{o2['id']}",
        headers=headers,
        json={
            "supplier_id": supplier_id,
            "lines": [{"product_id": prod["id"], "quantity": 2, "unit_cost": "1000.00"}],
        },
    )
    assert blocked_p_edit.status_code == 422

    refreshed_prod = client.get(f"/api/v1/products/{prod['id']}", headers=headers).json()
    assert refreshed_prod["current_stock"] == 15
    assert refreshed_prod["cost_price_1"] == "1000.00"

    # Pago parcial individual sobre o1 ($4000) y luego pago masivo del resto ($6000 + $5000)
    pay_resp = client.post(
        f"/api/v1/purchase-orders/{o1['id']}/payments",
        headers=headers,
        json={"cash_account_id": caja_id, "amount": "4000.00"},
    )
    assert pay_resp.status_code == 200
    assert pay_resp.json()["payment_status"] == "PARTIAL"

    batch_pay = client.post(
        "/api/v1/purchase-orders/batch/payments",
        headers=headers,
        json={"order_ids": [o1["id"], o2["id"]], "cash_account_id": caja_id},
    )
    assert batch_pay.status_code == 200
    assert batch_pay.json()["processed_count"] == 2

    # Verificar que cada pago parcial/total se registró automáticamente en Gastos
    expenses = client.get("/api/v1/cash-movements?expenses_only=true", headers=headers).json()
    assert len(expenses) == 3
    assert all(e["expense_category_name"] == "Compra de Mercadería" for e in expenses)
    amounts = sorted(e["amount"] for e in expenses)
    assert amounts == ["4000.00", "5000.00", "6000.00"]

    # Filtro por búsqueda de número P00002 y estado PAID
    search_resp = client.get(
        "/api/v1/purchase-orders?search=P00002&payment_status=PAID",
        headers=headers,
    )
    assert search_resp.status_code == 200
    assert len(search_resp.json()) == 1
    assert search_resp.json()[0]["order_number"] == "P00002"

    # Proveedor con compras registradas no se puede eliminar (422); uno sin compras sí (204)
    blocked_sup = client.delete(f"/api/v1/suppliers/{supplier_id}", headers=headers)
    assert blocked_sup.status_code == 422

    temp_sup = client.post(
        "/api/v1/suppliers",
        headers=headers,
        json={"name": "Proveedor Temporal", "city": "Paraná"},
    ).json()
    assert temp_sup["city"] == "Paraná"
    ok_sup = client.delete(f"/api/v1/suppliers/{temp_sup['id']}", headers=headers)
    assert ok_sup.status_code == 204

    # Importar proveedores desde CSV y exportar en Excel (.xlsx) y CSV (.csv)
    import base64

    csv_suppliers = (
        "Proveedor;CUIT;Condición IVA;Ciudad\n"
        "Molinos Río;30500858628;Responsable Inscripto;Victoria\n"
        "Distribuidora Litoral;;Monotributo;Concordia\n"
    ).encode()
    imp_sup = client.post(
        "/api/v1/suppliers/import",
        headers=headers,
        json={
            "filename": "proveedores.csv",
            "content_base64": base64.b64encode(csv_suppliers).decode("ascii"),
            "update_existing": True,
        },
    )
    assert imp_sup.status_code == 200
    assert imp_sup.json()["created_count"] == 2

    exp_sup_csv = client.get("/api/v1/suppliers/export?format=csv", headers=headers)
    assert exp_sup_csv.status_code == 200
    assert "Victoria" in exp_sup_csv.content.decode("utf-8-sig")
    exp_sup_xlsx = client.get("/api/v1/suppliers/export?format=xlsx", headers=headers)
    assert exp_sup_xlsx.status_code == 200
    assert exp_sup_xlsx.content[:2] == b"PK"
