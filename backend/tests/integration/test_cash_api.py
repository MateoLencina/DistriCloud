"""Pruebas de integración HTTP para /api/v1/cash-accounts dinámicas y movimientos (#52)."""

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


def test_dynamic_cash_accounts_abm_types_deletion_and_movements_end_to_end(
    cash_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = cash_client

    # 1. Al consultar cuentas en una base limpia, devuelve 0 cuentas precreadas
    acc_resp = client.get("/api/v1/cash-accounts", headers=headers)
    assert acc_resp.status_code == 200
    assert acc_resp.json() == []

    # 2. Crear cuentas dinámicas con distintos tipos y detalles
    caja = client.post(
        "/api/v1/cash-accounts",
        headers=headers,
        json={
            "name": "Caja Mostrador",
            "account_type": "CASH",
            "details": "Efectivo en local principal",
        },
    ).json()
    mp = client.post(
        "/api/v1/cash-accounts",
        headers=headers,
        json={
            "name": "MP Cuenta Temporal",
            "account_type": "DIGITAL_WALLET",
            "details": "Alias: distri.mp",
        },
    ).json()
    cheques = client.post(
        "/api/v1/cash-accounts",
        headers=headers,
        json={
            "name": "Cartera de Cheques",
            "account_type": "CHECKS",
            "details": "eCheqs y cheques físicos de clientes",
        },
    ).json()

    caja_id = caja["id"]
    mp_id = mp["id"]

    # 3. Eliminar físicamente una cuenta sin movimientos (Cartera de Cheques -> 204)
    del_empty = client.delete(f"/api/v1/cash-accounts/{cheques['id']}", headers=headers)
    assert del_empty.status_code == 204

    # 4. Editar nombre, tipo y detalle de una cuenta existente
    upd_resp = client.put(
        f"/api/v1/cash-accounts/{mp_id}",
        headers=headers,
        json={
            "name": "Banco Nación Cta. Cte.",
            "account_type": "BANK_ACCOUNT",
            "details": "Alias: distri.bna • CBU 0110000",
        },
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["name"] == "Banco Nación Cta. Cte."
    assert upd_resp.json()["account_type"] == "BANK_ACCOUNT"
    assert upd_resp.json()["details"] == "Alias: distri.bna • CBU 0110000"

    # 5. Crear categoría de gasto, ingreso, gasto y transferencia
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
            "to_account_id": mp_id,
            "amount": "10000.00",
            "description": "Depósito BNA",
        },
    )
    assert trf_resp.status_code == 201

    # 6. Una cuenta con movimientos NO puede eliminarse físicamente (422), pero sí archivarse
    del_blocked = client.delete(f"/api/v1/cash-accounts/{caja_id}", headers=headers)
    assert del_blocked.status_code == 422

    arch_resp = client.patch(
        f"/api/v1/cash-accounts/{mp_id}/status",
        headers=headers,
        json={"is_active": False},
    )
    assert arch_resp.status_code == 200
    assert arch_resp.json()["is_active"] is False
    assert arch_resp.json()["has_movements"] is True

    movs_resp = client.get("/api/v1/cash-movements", headers=headers)
    assert movs_resp.status_code == 200
    assert len(movs_resp.json()) == 4
