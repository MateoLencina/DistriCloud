"""Pruebas de integración HTTP end-to-end para /api/v1/auth con SQLite en memoria."""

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
def auth_client() -> Generator[TestClient]:
    """Crea una base SQLite aislada en memoria con Argon2 y JWT reales."""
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
        yield client


def test_full_auth_flow_login_me_and_partner_creation(auth_client: TestClient) -> None:
    # 1. Sin token, /me devuelve 401
    unauth = auth_client.get("/api/v1/auth/me")
    assert unauth.status_code == 401

    # 2. Credenciales erroneas devuelven 401
    bad_login = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@districloud.com", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    # 3. Login correcto con Argon2 + JWT real
    login_resp = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@districloud.com", "password": "AdminPassword123!"},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 4. Consultar perfil propio /me
    me_resp = auth_client.get("/api/v1/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "admin@districloud.com"
    assert me_resp.json()["role"] == "ADMIN"

    # 5. Admin registra a su socio (201) y evita duplicado (409)
    create_resp = auth_client.post(
        "/api/v1/auth/users",
        headers=headers,
        json={
            "full_name": "Socio Ventas",
            "email": "socio@districloud.com",
            "password": "SocioPassword123!",
            "role": "PARTNER",
        },
    )
    assert create_resp.status_code == 201

    dup_resp = auth_client.post(
        "/api/v1/auth/users",
        headers=headers,
        json={
            "full_name": "Socio Duplicado",
            "email": "socio@districloud.com",
            "password": "SocioPassword123!",
            "role": "PARTNER",
        },
    )
    assert dup_resp.status_code == 409

    # 6. El socio puede iniciar sesion, pero recibe 403 si intenta crear otro usuario
    partner_login = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "socio@districloud.com", "password": "SocioPassword123!"},
    )
    assert partner_login.status_code == 200
    partner_headers = {"Authorization": f"Bearer {partner_login.json()['access_token']}"}

    forbidden = auth_client.post(
        "/api/v1/auth/users",
        headers=partner_headers,
        json={
            "full_name": "Intento No Autorizado",
            "email": "otro@districloud.com",
            "password": "SocioPassword123!",
            "role": "PARTNER",
        },
    )
    assert forbidden.status_code == 403
