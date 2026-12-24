"""Pruebas de integración HTTP end-to-end para /api/v1/suppliers y /purchase-orders."""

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


def test_suppliers_and_purchase_orders_end_to_end(
    purchase_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = purchase_client

    # 1. Inicializar cuentas de caja y crear producto + proveedor (solo con nombre!)
    accounts = client.get("/api/v1/cash-accounts", headers=headers).json()
    caja_id = accounts[0]["id"]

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

    # 2. Crear pedido de compra de 10 unidades a $1000
    order_resp = client.post(
        "/api/v1/purchase-orders",
        headers=headers,
        json={
            "supplier_id": supplier_id,
            "lines": [
                {
                    "product_id": prod["id"],
                    "quantity": 10,
                    "unit_cost": "1000.00",
                }
            ],
            "update_product_costs": True,
        },
    )
    assert order_resp.status_code == 201
    order_id = order_resp.json()["id"]
    assert order_resp.json()["total_amount"] == "10000.00"

    # 3. Entregar pedido -> suma 10 unidades al stock
    deliv_resp = client.post(
        f"/api/v1/purchase-orders/{order_id}/deliver",
        headers=headers,
    )
    assert deliv_resp.status_code == 200
    assert deliv_resp.json()["delivery_status"] == "DELIVERED"

    refreshed_prod = client.get(f"/api/v1/products/{prod['id']}", headers=headers).json()
    assert refreshed_prod["current_stock"] == 10
    assert refreshed_prod["cost_price_1"] == "1000.00"

    # 4. Registrar pago parcial de $4000 desde Caja (Efectivo) (queda en negativo -$4000)
    pay_resp = client.post(
        f"/api/v1/purchase-orders/{order_id}/payments",
        headers=headers,
        json={"cash_account_id": caja_id, "amount": "4000.00"},
    )
    assert pay_resp.status_code == 200
    assert pay_resp.json()["payment_status"] == "PARTIAL"
    assert pay_resp.json()["remaining_amount"] == "6000.00"
