"""Pruebas de integración HTTP end-to-end para /api/v1/customers y /sale-orders."""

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


def test_customers_sale_orders_discounts_and_account_receivable_end_to_end(
    sales_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = sales_client

    accounts = client.get("/api/v1/cash-accounts", headers=headers).json()
    caja_id = accounts[0]["id"]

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

    # Crear venta: 10 u. a $600 ($6000) con monto fijo de descuento $500 -> $5500
    sale_resp = client.post(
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
    )
    assert sale_resp.status_code == 201
    order_id = sale_resp.json()["id"]
    assert sale_resp.json()["total_amount"] == "5500.00"

    # Entregar -> stock baja de 30 a 20
    deliv_resp = client.post(f"/api/v1/sale-orders/{order_id}/deliver", headers=headers)
    assert deliv_resp.status_code == 200
    refreshed_prod = client.get(f"/api/v1/products/{prod['id']}", headers=headers).json()
    assert refreshed_prod["current_stock"] == 20

    # Cobro parcial de $2000 -> quedan $3500 en Cuenta Corriente del cliente
    pay_resp = client.post(
        f"/api/v1/sale-orders/{order_id}/payments",
        headers=headers,
        json={"cash_account_id": caja_id, "amount": "2000.00"},
    )
    assert pay_resp.status_code == 200
    assert pay_resp.json()["remaining_amount"] == "3500.00"

    customers = client.get("/api/v1/customers", headers=headers).json()
    assert customers[0]["pending_balance"] == "3500.00"
