"""Pruebas de integración HTTP sobre /health, /system/overview y /system/dashboard (#48)."""

from collections.abc import Generator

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


def test_health_overview_and_executive_dashboard_endpoints() -> None:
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
        health_resp = client.get("/api/v1/health")
        assert health_resp.status_code == 200
        assert health_resp.json()["status"] == "ok"

        overview_resp = client.get("/api/v1/system/overview")
        assert overview_resp.status_code == 200
        payload = overview_resp.json()
        assert payload["cloud_ready"] is True
        assert len(payload["modules"]) == 7

        login = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@districloud.com", "password": "AdminPassword123!"},
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        # Inicializar cajas y crear un pedido de venta confirmado para verificar colas del tablero
        client.get("/api/v1/cash-accounts", headers=headers)
        prod = client.post(
            "/api/v1/products",
            headers=headers,
            json={
                "name": "Producto Tablero",
                "initial_stock": 0,
                "cost_price_1": "500.00",
                "sale_price": "800.00",
            },
        ).json()
        cust = client.post(
            "/api/v1/customers",
            headers=headers,
            json={"name": "Kiosco Tablero"},
        ).json()
        client.post(
            "/api/v1/sale-orders",
            headers=headers,
            json={
                "customer_id": cust["id"],
                "initial_status": "CONFIRMED",
                "lines": [{"product_id": prod["id"], "quantity": 2, "unit_price": "800.00"}],
            },
        )

        dash_resp = client.get("/api/v1/system/dashboard", headers=headers)
        assert dash_resp.status_code == 200
        dash = dash_resp.json()
        assert dash["sales_to_deliver_count"] == 1
        assert dash["today_orders_count"] == 1
        assert dash["today_sales_total"] == "1600.00"
        assert dash["total_receivable"] == "1600.00"
        assert dash["critical_stock_count"] == 1
        assert len(dash["recent_sales"]) == 1
