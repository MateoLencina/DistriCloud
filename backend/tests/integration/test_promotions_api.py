"""Pruebas end-to-end para el módulo de Promociones y Ofertas (#44)."""

from collections.abc import Generator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.infrastructure.db.models  # noqa: F401
from app.application.services.auth_service import AuthService
from app.core.config import get_settings
from app.domain.entities.promotions import today_argentina
from app.infrastructure.db.base import Base
from app.infrastructure.db.session import get_db_session
from app.infrastructure.repositories.sqlalchemy_user_repository import SqlAlchemyUserRepository
from app.infrastructure.security.argon2_hasher import Argon2PasswordHasher
from app.infrastructure.security.jwt_token_provider import JwtTokenProvider
from app.main import create_app


@pytest.fixture
def promos_client() -> Generator[tuple[TestClient, dict[str, str]]]:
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


def test_promotions_crud_types_and_automatic_date_expiration(
    promos_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = promos_client
    today = today_argentina()
    yesterday = today - timedelta(days=1)
    week_ago = today - timedelta(days=7)
    next_week = today + timedelta(days=7)

    cat = client.post("/api/v1/categories", headers=headers, json={"name": "Limpieza"}).json()
    prod = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "code": "100",
            "name": "Producto A",
            "category_id": cat["id"],
            "initial_stock": 50,
            "cost_price_1": "650.00",
            "sale_price": "1000.00",
        },
    ).json()

    # 1. Precio temporal vigente por 1 semana ($1000 -> $900)
    temp_resp = client.post(
        "/api/v1/promotions",
        headers=headers,
        json={
            "name": "Oferta Semanal Producto A",
            "promotion_type": "TEMPORARY_PRICE",
            "start_date": str(today),
            "end_date": str(next_week),
            "product_id": prod["id"],
            "promo_price": "900.00",
        },
    )
    assert temp_resp.status_code == 201
    temp_promo = temp_resp.json()
    assert temp_promo["status"] == "ACTIVE"
    assert temp_promo["product_base_price"] == "1000.00"
    assert temp_promo["promo_price"] == "900.00"

    # 2. Precio temporal con fecha vencida -> queda EXPIRED automáticamente sin pisar el producto
    expired_resp = client.post(
        "/api/v1/promotions",
        headers=headers,
        json={
            "name": "Oferta Semana Pasada",
            "promotion_type": "TEMPORARY_PRICE",
            "start_date": str(week_ago),
            "end_date": str(yesterday),
            "product_id": prod["id"],
            "promo_price": "850.00",
        },
    )
    assert expired_resp.status_code == 201
    assert expired_resp.json()["status"] == "EXPIRED"

    # 3. Oferta por bulto: llevando 12 u. queda a $10.000
    bulk_resp = client.post(
        "/api/v1/promotions",
        headers=headers,
        json={
            "name": "Bulto x12 Producto A",
            "promotion_type": "BULK_PRICE",
            "start_date": str(today),
            "product_id": prod["id"],
            "min_quantity": 12,
            "pack_price": "10000.00",
        },
    )
    assert bulk_resp.status_code == 201
    assert bulk_resp.json()["status"] == "ACTIVE"

    # 4. Promo 6x5, descuento por categoría y descuento por monto de factura (> $50.000 -> 5%)
    mxn_resp = client.post(
        "/api/v1/promotions",
        headers=headers,
        json={
            "name": "Bonificación 6x5",
            "promotion_type": "BUY_X_PAY_Y",
            "start_date": str(today),
            "product_id": prod["id"],
            "min_quantity": 6,
            "pay_quantity": 5,
        },
    )
    assert mxn_resp.status_code == 201

    cat_resp = client.post(
        "/api/v1/promotions",
        headers=headers,
        json={
            "name": "10% OFF Limpieza",
            "promotion_type": "CATEGORY_DISCOUNT",
            "start_date": str(today),
            "end_date": str(next_week),
            "category_id": cat["id"],
            "discount_percent": "10.00",
        },
    )
    assert cat_resp.status_code == 201

    thresh_resp = client.post(
        "/api/v1/promotions",
        headers=headers,
        json={
            "name": "5% OFF Compras > $50.000",
            "promotion_type": "ORDER_THRESHOLD_DISCOUNT",
            "start_date": str(today),
            "threshold_amount": "50000.00",
            "discount_percent": "5.00",
        },
    )
    assert thresh_resp.status_code == 201

    # Filtrar solo vigentes excluye la vencida
    active_list = client.get("/api/v1/promotions?only_active=true", headers=headers).json()
    assert len(active_list) == 5
    all_list = client.get("/api/v1/promotions", headers=headers).json()
    assert len(all_list) == 6

    # Pausar, editar y eliminar
    paused = client.patch(
        f"/api/v1/promotions/{bulk_resp.json()['id']}/status",
        headers=headers,
        json={"is_active": False},
    )
    assert paused.status_code == 200
    assert paused.json()["status"] == "PAUSED"

    updated = client.put(
        f"/api/v1/promotions/{temp_promo['id']}",
        headers=headers,
        json={
            "name": "Oferta Semanal Actualizada",
            "promotion_type": "TEMPORARY_PRICE",
            "start_date": str(today),
            "end_date": str(next_week),
            "product_id": prod["id"],
            "promo_price": "920.00",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["promo_price"] == "920.00"

    # Validación de regla de negocio: end_date anterior a start_date -> 422
    bad_dates = client.post(
        "/api/v1/promotions",
        headers=headers,
        json={
            "name": "Fechas inválidas",
            "promotion_type": "TEMPORARY_PRICE",
            "start_date": str(next_week),
            "end_date": str(today),
            "product_id": prod["id"],
            "promo_price": "900.00",
        },
    )
    assert bad_dates.status_code == 422

    deleted = client.delete(f"/api/v1/promotions/{expired_resp.json()['id']}", headers=headers)
    assert deleted.status_code == 204
