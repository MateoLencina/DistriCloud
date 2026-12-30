"""Pruebas de integración HTTP end-to-end para /api/v1/customers y /sale-orders (#15)."""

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
def sales_client() -> Generator[tuple[TestClient, dict[str, str]]]:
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


def test_customers_sale_orders_batch_actions_and_filters_end_to_end(
    sales_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = sales_client

    created_acc = client.post(
        "/api/v1/cash-accounts",
        headers=headers,
        json={"name": "Caja Ventas", "account_type": "CASH"},
    ).json()
    caja_id = created_acc["id"]

    prod = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "name": "Chocolatín",
            "initial_stock": 30,
            "cost_price_1": "400.00",
            "sale_price": "600.00",
        },
    ).json()

    cust_resp = client.post(
        "/api/v1/customers",
        headers=headers,
        json={"name": "Kiosco Terminal", "email": "terminal@kiosco.com"},
    )
    assert cust_resp.status_code == 201
    customer_id = cust_resp.json()["id"]

    # Crear 2 ventas correlativas (S00001 y S00002) en estado DRAFT
    s1 = client.post(
        "/api/v1/sale-orders",
        headers=headers,
        json={
            "customer_id": customer_id,
            "lines": [
                {
                    "product_id": prod["id"],
                    "quantity": 10,
                    "unit_price": "600.00",
                    "discount_percent": "0.00",
                }
            ],
            "global_discount_amount": "500.00",
        },
    ).json()
    s2 = client.post(
        "/api/v1/sale-orders",
        headers=headers,
        json={
            "customer_id": customer_id,
            "lines": [{"product_id": prod["id"], "quantity": 5, "unit_price": "600.00"}],
        },
    ).json()
    assert s1["order_number"] == "S00001"
    assert s2["order_number"] == "S00002"
    assert s1["total_amount"] == "5500.00"
    assert s2["total_amount"] == "3000.00"

    # Editar pedido S00002 mientras está en DRAFT (y luego en CONFIRMED sigue editable)
    edit_draft = client.put(
        f"/api/v1/sale-orders/{s2['id']}",
        headers=headers,
        json={
            "customer_id": customer_id,
            "lines": [{"product_id": prod["id"], "quantity": 6, "unit_price": "600.00"}],
        },
    )
    assert edit_draft.status_code == 200
    assert edit_draft.json()["total_amount"] == "3600.00"

    # Confirmar ambos en lote -> stock sigue intacto en 30
    conf_resp = client.post(
        "/api/v1/sale-orders/batch/confirm",
        headers=headers,
        json={"order_ids": [s1["id"], s2["id"]]},
    )
    assert conf_resp.status_code == 200
    assert conf_resp.json()["processed_count"] == 2
    prod_before = client.get(f"/api/v1/products/{prod['id']}", headers=headers).json()
    assert prod_before["current_stock"] == 30

    # Editar S00002 estando en CONFIRMED (volverlo a 5 unidades) -> permitido!
    edit_conf = client.put(
        f"/api/v1/sale-orders/{s2['id']}",
        headers=headers,
        json={
            "customer_id": customer_id,
            "lines": [{"product_id": prod["id"], "quantity": 5, "unit_price": "600.00"}],
        },
    )
    assert edit_conf.status_code == 200
    assert edit_conf.json()["total_amount"] == "3000.00"

    # Entregar ambos en lote -> stock baja de 30 a 15 (30 - 10 - 5)
    deliv_resp = client.post(
        "/api/v1/sale-orders/batch/deliver",
        headers=headers,
        json={"order_ids": [s1["id"], s2["id"]]},
    )
    assert deliv_resp.status_code == 200
    assert deliv_resp.json()["processed_count"] == 2

    # Una vez DELIVERED (Entregado), el pedido NO se puede editar (422)
    blocked_edit = client.put(
        f"/api/v1/sale-orders/{s2['id']}",
        headers=headers,
        json={
            "customer_id": customer_id,
            "lines": [{"product_id": prod["id"], "quantity": 2, "unit_price": "600.00"}],
        },
    )
    assert blocked_edit.status_code == 422
    refreshed_prod = client.get(f"/api/v1/products/{prod['id']}", headers=headers).json()
    assert refreshed_prod["current_stock"] == 15

    # Cobro parcial de $2000 sobre s1 -> quedan $3500 + $3000 = $6500 en Cta. Cte.
    pay_resp = client.post(
        f"/api/v1/sale-orders/{s1['id']}/payments",
        headers=headers,
        json={"cash_account_id": caja_id, "amount": "2000.00"},
    )
    assert pay_resp.status_code == 200
    customers = client.get("/api/v1/customers", headers=headers).json()
    assert customers[0]["pending_balance"] == "6500.00"

    # Cobro masivo de ambos saldos pendientes -> Cuenta Corriente queda en $0.00
    batch_pay = client.post(
        "/api/v1/sale-orders/batch/payments",
        headers=headers,
        json={"order_ids": [s1["id"], s2["id"]], "cash_account_id": caja_id},
    )
    assert batch_pay.status_code == 200
    assert batch_pay.json()["processed_count"] == 2
    customers_after = client.get("/api/v1/customers", headers=headers).json()
    assert customers_after[0]["pending_balance"] == "0.00"

    # Filtro por búsqueda S00001
    filtered = client.get(
        "/api/v1/sale-orders?search=S00001&exclude_cancelled=true",
        headers=headers,
    )
    assert filtered.status_code == 200
    assert len(filtered.json()) == 1
    assert filtered.json()[0]["order_number"] == "S00001"

    # Cliente con pedidos activos/entregados no puede eliminarse (422)
    blocked_del = client.delete(f"/api/v1/customers/{customer_id}", headers=headers)
    assert blocked_del.status_code == 422

    # Cliente sin pedidos activos (o solo con pedidos cancelados de prueba) sí se elimina (204)
    temp_cust = client.post(
        "/api/v1/customers",
        headers=headers,
        json={"name": "Kiosco Temporal", "city": "Concepción del Uruguay"},
    ).json()
    assert temp_cust["city"] == "Concepción del Uruguay"
    ok_del = client.delete(f"/api/v1/customers/{temp_cust['id']}", headers=headers)
    assert ok_del.status_code == 204

    # Importar clientes desde CSV estilo Odoo (con prefijo AR en CUIT y Ciudad) y exportar Excel/CSV
    import base64

    csv_customers = (
        "Nombre,NIF,Responsabilidad AFIP,Ciudad,Calle,Teléfono,Correo electrónico\n"
        "Kiosco La Plaza,AR20123456786,Responsable Monotributo,Colón,"
        "12 de Abril 150,3447-400100,plaza@mail.com\n"
        "Despensa Sur,,Consumidor Final,Gualeguaychú,Urquiza 800,,\n"
    ).encode()
    imp_cust = client.post(
        "/api/v1/customers/import",
        headers=headers,
        json={
            "filename": "clientes_odoo.csv",
            "content_base64": base64.b64encode(csv_customers).decode("ascii"),
            "update_existing": True,
        },
    )
    assert imp_cust.status_code == 200
    assert imp_cust.json()["created_count"] == 2

    exp_cust_csv = client.get("/api/v1/customers/export?format=csv", headers=headers)
    assert exp_cust_csv.status_code == 200
    assert "Colón" in exp_cust_csv.content.decode("utf-8-sig")
    exp_cust_xlsx = client.get("/api/v1/customers/export?format=xlsx", headers=headers)
    assert exp_cust_xlsx.status_code == 200
    assert exp_cust_xlsx.content[:2] == b"PK"
