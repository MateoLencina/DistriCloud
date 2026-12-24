"""Pruebas de integración HTTP end-to-end para /api/v1/cash-accounts y /cash-movements."""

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
def cash_client() -> Generator[tuple[TestClient, dict[str, str]]]:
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


def test_cash_accounts_expense_categories_and_movements_end_to_end(
    cash_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = cash_client

    # 1. Al consultar cuentas por primera vez, siembra Caja (Efectivo), Cuenta 1 y Cuenta 2
    acc_resp = client.get("/api/v1/cash-accounts", headers=headers)
    assert acc_resp.status_code == 200
    accounts = acc_resp.json()
    assert [a["name"] for a in accounts] == ["Caja (Efectivo)", "Cuenta 1", "Cuenta 2"]

    caja_id = accounts[0]["id"]
    cuenta_1_id = accounts[1]["id"]

    # 2. Renombrar Cuenta 1 -> MP Cuenta Principal
    ren_resp = client.put(
        f"/api/v1/cash-accounts/{cuenta_1_id}",
        headers=headers,
        json={"name": "MP Cuenta Principal"},
    )
    assert ren_resp.status_code == 200
    assert ren_resp.json()["name"] == "MP Cuenta Principal"

    # 3. Crear nueva categoria de gasto y cargar saldo inicial + gasto + transferencia
    cat_resp = client.post(
        "/api/v1/expense-categories",
        headers=headers,
        json={"name": "Bolsas Camiseta"},
    )
    assert cat_resp.status_code == 201
    cat_id = cat_resp.json()["id"]

    inc_resp = client.post(
        "/api/v1/cash-movements/incomes",
        headers=headers,
        json={
            "cash_account_id": caja_id,
            "amount": "25000.00",
            "description": "Arqueo inicial",
        },
    )
    assert inc_resp.status_code == 201
    assert inc_resp.json()["resulting_balance"] == "25000.00"

    exp_resp = client.post(
        "/api/v1/cash-movements/expenses",
        headers=headers,
        json={
            "cash_account_id": caja_id,
            "expense_category_id": cat_id,
            "amount": "4500.00",
            "description": "2 paquetes de bolsas",
        },
    )
    assert exp_resp.status_code == 201
    assert exp_resp.json()["resulting_balance"] == "20500.00"

    trf_resp = client.post(
        "/api/v1/cash-movements/transfers",
        headers=headers,
        json={
            "from_account_id": caja_id,
            "to_account_id": cuenta_1_id,
            "amount": "10000.00",
            "description": "Fondeo MP",
        },
    )
    assert trf_resp.status_code == 201

    movs_resp = client.get("/api/v1/cash-movements", headers=headers)
    assert movs_resp.status_code == 200
    assert len(movs_resp.json()) == 4
