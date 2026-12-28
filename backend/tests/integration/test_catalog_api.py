"""Pruebas de integración HTTP end-to-end para Catálogo, Eliminación e Importación (#19)."""

import base64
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


def test_catalog_import_export_and_delete_endpoints_end_to_end(
    catalog_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = catalog_client

    cat_resp = client.post("/api/v1/categories", headers=headers, json={"name": "Snacks"})
    assert cat_resp.status_code == 201
    category_id = cat_resp.json()["id"]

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
    product_id = prod_resp.json()["id"]

    # Importar productos estilo Odoo por CSV
    csv_content = (
        "Referencia interna,Nombre,Categoría de producto,Coste,Precio de venta,Cantidad a mano\n"
        ",Agua oxigenada,Farmacia,800,1100,10\n"
        ",Agujas Indio,Mercería,350,600,5\n"
    ).encode()
    imp_resp = client.post(
        "/api/v1/products/import",
        headers=headers,
        json={
            "filename": "odoo.csv",
            "content_base64": base64.b64encode(csv_content).decode("ascii"),
        },
    )
    assert imp_resp.status_code == 200
    assert imp_resp.json()["created_count"] == 2

    # Exportar en Excel (.xlsx) y reimportar ese mismo binario .xlsx
    exp_xlsx = client.get("/api/v1/products/export?format=xlsx", headers=headers)
    assert exp_xlsx.status_code == 200
    assert len(exp_xlsx.content) > 100

    reimp = client.post(
        "/api/v1/products/import",
        headers=headers,
        json={
            "filename": "exportado.xlsx",
            "content_base64": base64.b64encode(exp_xlsx.content).decode("ascii"),
            "update_existing": True,
        },
    )
    assert reimp.status_code == 200
    assert reimp.json()["updated_count"] == 3

    # Incluso si un producto estuvo en un pedido de prueba CANCELADO, se puede eliminar!
    sup = client.post("/api/v1/suppliers", headers=headers, json={"name": "El Rey"}).json()
    p_ord = client.post(
        "/api/v1/purchase-orders",
        headers=headers,
        json={
            "supplier_id": sup["id"],
            "lines": [{"product_id": product_id, "quantity": 1, "unit_cost": "980.00"}],
        },
    ).json()
    client.post(f"/api/v1/purchase-orders/{p_ord['id']}/cancel", headers=headers)

    del_resp = client.delete(f"/api/v1/products/{product_id}", headers=headers)
    assert del_resp.status_code == 204
    assert len(client.get("/api/v1/products", headers=headers).json()) == 2

    # Eliminar una categoría deja los productos asociados como "Sin categoría"
    cats = client.get("/api/v1/categories", headers=headers).json()
    farmacia_cat = next(c for c in cats if c["name"] == "Farmacia")
    del_cat = client.delete(f"/api/v1/categories/{farmacia_cat['id']}", headers=headers)
    assert del_cat.status_code == 204
    prods_after_cat = client.get("/api/v1/products", headers=headers).json()
    agua_prod = next(p for p in prods_after_cat if p["name"] == "Agua oxigenada")
    assert agua_prod["category_id"] is None
    assert agua_prod["category_name"] == "Sin categoría"
