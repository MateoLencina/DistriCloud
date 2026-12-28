"""Pruebas de integración HTTP para /api/v1/fiscal-profile, CSR y autorización CAE ARCA (#24)."""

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


def test_fiscal_profile_csr_generation_and_arca_cae_authorization_end_to_end(
    fiscal_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = fiscal_client

    prof = client.get("/api/v1/fiscal-profile", headers=headers).json()
    assert prof["is_fiscal_enabled"] is False
    assert prof["arca_environment"] == "DISABLED"

    # Generar CSR y clave privada RSA 2048 desde HTTP
    csr_resp = client.post(
        "/api/v1/fiscal-profile/generate-csr",
        headers=headers,
        json={"cuit": "30712345671", "business_name": "DistriCloud Mayorista SRL"},
    )
    assert csr_resp.status_code == 200
    assert csr_resp.json()["private_key_saved"] is True
    assert "BEGIN CERTIFICATE REQUEST" in csr_resp.json()["csr_pem"]

    # Activar Responsable Inscripto en modo SIMULACIÓN para obtener CAE + QR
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
            "arca_environment": "SIMULATION",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["has_private_key"] is True

    test_conn = client.post("/api/v1/fiscal-profile/test-connection", headers=headers)
    assert test_conn.status_code == 200
    assert test_conn.json()["ok"] is True

    prod = client.post(
        "/api/v1/products",
        headers=headers,
        json={"name": "Harina 000", "sale_price": "1105.00", "vat_rate": "10.50"},
    ).json()

    cust = client.post(
        "/api/v1/customers",
        headers=headers,
        json={
            "name": "Panadería La Espiga",
            "tax_id": "20123456786",
            "tax_condition": "MONOTRIBUTO",
        },
    ).json()

    sale = client.post(
        "/api/v1/sale-orders",
        headers=headers,
        json={
            "customer_id": cust["id"],
            "lines": [{"product_id": prod["id"], "quantity": 1, "unit_price": "1105.00"}],
        },
    ).json()
    assert sale["invoice_type"] == "FACTURA_A"
    assert sale["cae"] is None

    # Solicitar autorización electrónica CAE
    auth_resp = client.post(
        f"/api/v1/sale-orders/{sale['id']}/authorize-arca",
        headers=headers,
    )
    assert auth_resp.status_code == 200
    auth_data = auth_resp.json()
    assert len(auth_data["cae"]) == 14
    assert auth_data["fiscal_voucher_number"] == 1
    assert auth_data["arca_qr_url"].startswith("https://www.arca.gob.ar/fe/qr/?p=")
