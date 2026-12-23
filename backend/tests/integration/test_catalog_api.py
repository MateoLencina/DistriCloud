"""Pruebas de integración HTTP end-to-end para /api/v1/categories y /api/v1/products."""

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
def catalog_client() -> Generator[tuple[TestClient, dict[str, str]]]:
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


def test_catalog_and_stock_endpoints_end_to_end(
    catalog_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = catalog_client

    # Crear categoria
    cat_resp = client.post(
        "/api/v1/categories",
        headers=headers,
        json={"name": "Snacks"},
    )
    assert cat_resp.status_code == 201
    category_id = cat_resp.json()["id"]

    # Crear producto con 2 precios de costo, margen 30% y redondeo manual a $1300
    prod_resp = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "code": "SNK-10",
            "name": "Papas Fritas 100g",
            "category_id": category_id,
            "initial_stock": 15,
            "cost_price_1": "980.00",
            "cost_price_2": "1020.00",
            "margin_percent": "30.00",
            "sale_price": "1300.00",
        },
    )
    assert prod_resp.status_code == 201
    prod_data = prod_resp.json()
    product_id = prod_data["id"]
    assert prod_data["suggested_sale_price"] == "1274.00"
    assert prod_data["sale_price"] == "1300.00"
    assert prod_data["current_stock"] == 15

    # Ajustar stock (+5 unidades)
    adj_resp = client.post(
        f"/api/v1/products/{product_id}/stock-adjustments",
        headers=headers,
        json={"quantity_delta": 5, "notes": "Recuento fisico"},
    )
    assert adj_resp.status_code == 200
    assert adj_resp.json()["current_stock"] == 20

    # Verificar Kardex (2 movimientos: carga inicial + ajuste)
    kardex_resp = client.get(
        f"/api/v1/products/{product_id}/stock-movements",
        headers=headers,
    )
    assert kardex_resp.status_code == 200
    assert len(kardex_resp.json()) == 2

    # Alta rapida enviando UNICAMENTE el nombre del producto (#5)
    quick_resp = client.post(
        "/api/v1/products",
        headers=headers,
        json={"name": "Caramelos Masticables"},
    )
    assert quick_resp.status_code == 201
    quick_data = quick_resp.json()
    assert quick_data["code"] == "1"
    assert quick_data["category_id"] is None
    assert quick_data["category_name"] == "Sin categoría"
    assert quick_data["sale_price"] == "0.00"
