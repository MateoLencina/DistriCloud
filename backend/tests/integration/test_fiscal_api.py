"""Pruebas de integración HTTP para /api/v1/fiscal-profile y facturación opcional (#23)."""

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
def fiscal_client() -> Generator[tuple[TestClient, dict[str, str]]]:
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


def test_fiscal_profile_and_optional_argentine_invoicing_end_to_end(
    fiscal_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = fiscal_client

    # Por defecto viene desactivado
    prof = client.get("/api/v1/fiscal-profile", headers=headers).json()
    assert prof["is_fiscal_enabled"] is False

    # Activar Responsable Inscripto con CUIT válido
    updated = client.put(
        "/api/v1/fiscal-profile",
        headers=headers,
        json={
            "is_fiscal_enabled": True,
            "business_name": "DistriCloud Mayorista SRL",
            "cuit": "30712345671",
            "tax_condition": "RESPONSABLE_INSCRIPTO",
            "point_of_sale": 3,
            "gross_income_number": "908-112233-4",
            "fiscal_address": "Av. 9 de Julio 1200",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["cuit"] == "30-71234567-1"

    prod = client.post(
        "/api/v1/products",
        headers=headers,
        json={"name": "Harina 000", "sale_price": "1105.00", "vat_rate": "10.50"},
    ).json()
    assert prod["vat_rate"] == "10.50"

    cust = client.post(
        "/api/v1/customers",
        headers=headers,
        json={
            "name": "Panadería La Espiga",
            "tax_id": "20123456786",
            "tax_condition": "MONOTRIBUTO",
        },
    ).json()
    assert cust["tax_id"] == "20-12345678-6"

    # Venta RI -> Monotributista genera FACTURA_A con Neto $1000 + IVA 10.5% ($105) = $1105
    sale = client.post(
        "/api/v1/sale-orders",
        headers=headers,
        json={
            "customer_id": cust["id"],
            "lines": [{"product_id": prod["id"], "quantity": 1, "unit_price": "1105.00"}],
        },
    ).json()
    assert sale["invoice_type"] == "FACTURA_A"
    assert sale["net_amount"] == "1000.00"
    assert sale["vat_amount"] == "105.00"
