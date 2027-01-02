"""Pruebas de integración para Mostrador POS, Listas/Aumento de Precios y Agenda (#60)."""

from collections.abc import Generator
from datetime import timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.infrastructure.db.models  # noqa: F401
from app.application.services.auth_service import AuthService
from app.core.config import get_settings
from app.domain.entities.commercial import PriceList
from app.domain.entities.promotions import today_argentina
from app.infrastructure.db.base import Base
from app.infrastructure.db.session import get_db_session
from app.infrastructure.repositories.sqlalchemy_user_repository import SqlAlchemyUserRepository
from app.infrastructure.security.argon2_hasher import Argon2PasswordHasher
from app.infrastructure.security.jwt_token_provider import JwtTokenProvider
from app.main import create_app


@pytest.fixture
def commercial_client() -> Generator[tuple[TestClient, dict[str, str]]]:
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


def test_pricelists_customer_assignment_and_mass_price_update_with_dry_run(
    commercial_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = commercial_client

    # Regla de dominio: Lista Mayorista -10% con redondeo comercial $00/$50
    pl_domain = PriceList(
        name="Mayorista",
        adjustment_percent=Decimal("-10.00"),
        round_commercial=True,
    )
    # $1,520 - 10% = $1,368 -> redondea hacia arriba ($65..$99) a $1,400.00
    assert pl_domain.compute_unit_price(Decimal("1520.00")) == Decimal("1400.00")

    pl_resp = client.post(
        "/api/v1/price-lists",
        headers=headers,
        json={
            "name": "Mayorista -10%",
            "adjustment_percent": "-10.00",
            "round_commercial": True,
            "notes": "Clientes por bulto",
        },
    )
    assert pl_resp.status_code == 201
    pl = pl_resp.json()

    cust = client.post(
        "/api/v1/customers",
        headers=headers,
        json={
            "name": "Autoservicio Mayor",
            "city": "Concepción del Uruguay",
            "price_list_id": pl["id"],
        },
    ).json()
    assert cust["price_list_id"] == pl["id"]
    assert cust["price_list_name"] == "Mayorista -10%"

    lists = client.get("/api/v1/price-lists", headers=headers).json()
    assert len(lists) == 1
    assert lists[0]["assigned_customers_count"] == 1

    # Editar y luego eliminar lista de precios (desvincula limpiamente al cliente)
    upd_pl = client.put(
        f"/api/v1/price-lists/{pl['id']}",
        headers=headers,
        json={
            "name": "Mayorista Especial -12%",
            "adjustment_percent": "-12.00",
            "round_commercial": True,
            "is_active": True,
            "notes": "Actualizada",
        },
    )
    assert upd_pl.status_code == 200
    assert Decimal(upd_pl.json()["adjustment_percent"]) == Decimal("-12.00")

    del_pl = client.delete(f"/api/v1/price-lists/{pl['id']}", headers=headers)
    assert del_pl.status_code == 204
    cust_after = client.get("/api/v1/customers", headers=headers).json()[0]
    assert cust_after["price_list_id"] is None

    # Actualización masiva de precios % en Catálogo
    cat = client.post(
        "/api/v1/categories",
        headers=headers,
        json={"name": "Limpieza"},
    ).json()
    prod = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "code": "301",
            "name": "Lavandina 1L",
            "category_id": cat["id"],
            "initial_stock": 20,
            "cost_price_1": "1000.00",
            "cost_price_2": "950.00",
            "margin_percent": "30.00",
            "sale_price": "1300.00",
        },
    ).json()

    # 1) Simulación dry_run=True (+10% Costo 1, margen 30% s/venta: 1100 / 0.70 = 1571.43 -> $1600)
    sim = client.post(
        "/api/v1/products/mass-price-update",
        headers=headers,
        json={
            "target": "COST_1_AND_SALE",
            "percentage": "10.00",
            "category_id": cat["id"],
            "round_commercial": True,
            "dry_run": True,
        },
    )
    assert sim.status_code == 200
    sim_body = sim.json()
    assert sim_body["dry_run"] is True
    assert sim_body["updated_count"] == 1
    assert Decimal(sim_body["items"][0]["new_cost_1"]) == Decimal("1100.00")
    assert Decimal(sim_body["items"][0]["new_sale_price"]) == Decimal("1600.00")

    # Verificar que en dry_run no cambió en base de datos
    unchanged = client.get(f"/api/v1/products/{prod['id']}", headers=headers).json()
    assert Decimal(unchanged["cost_price_1"]) == Decimal("1000.00")
    assert Decimal(unchanged["sale_price"]) == Decimal("1300.00")

    # 2) Aplicación real dry_run=False
    applied = client.post(
        "/api/v1/products/mass-price-update",
        headers=headers,
        json={
            "target": "COST_1_AND_SALE",
            "percentage": "10.00",
            "category_id": cat["id"],
            "round_commercial": True,
            "dry_run": False,
        },
    )
    assert applied.status_code == 200
    changed = client.get(f"/api/v1/products/{prod['id']}", headers=headers).json()
    assert Decimal(changed["cost_price_1"]) == Decimal("1100.00")
    assert Decimal(changed["sale_price"]) == Decimal("1600.00")


def test_pos_checkout_executes_order_stock_deduction_and_cash_collection_atomically(
    commercial_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = commercial_client

    caja = client.post(
        "/api/v1/cash-accounts",
        headers=headers,
        json={"name": "Caja Mostrador", "account_type": "CASH"},
    ).json()

    prod = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "code": "205",
            "name": "Galletitas Surtidas",
            "initial_stock": 15,
            "cost_price_1": "1200.00",
            "sale_price": "2000.00",
        },
    ).json()

    # Venta rápida en mostrador sin cliente explícito (3 u. x $2000 = $6000, paga con $10000)
    pos_resp = client.post(
        "/api/v1/pos/checkout",
        headers=headers,
        json={
            "cash_account_id": caja["id"],
            "tendered_amount": "10000.00",
            "lines": [
                {
                    "product_id": prod["id"],
                    "quantity": 3,
                    "unit_price": "2000.00",
                    "discount_percent": "0.00",
                }
            ],
        },
    )
    assert pos_resp.status_code == 201
    body = pos_resp.json()
    assert body["order"]["delivery_status"] == "DELIVERED"
    assert body["order"]["payment_status"] == "PAID"
    assert body["order"]["customer_name"] == "Consumidor Final Mostrador"
    assert Decimal(body["collected_amount"]) == Decimal("6000.00")
    assert Decimal(body["change_amount"]) == Decimal("4000.00")
    assert body["cash_account_name"] == "Caja Mostrador"

    # Stock descontado (15 -> 12) y Caja acreditada ($0 -> $6,000)
    prod_after = client.get(f"/api/v1/products/{prod['id']}", headers=headers).json()
    assert prod_after["current_stock"] == 12

    accounts_after = client.get("/api/v1/cash-accounts", headers=headers).json()
    assert Decimal(accounts_after[0]["current_balance"]) == Decimal("6000.00")


def test_agenda_overview_tracks_overdue_today_upcoming_and_dashboard_counters(
    commercial_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = commercial_client
    today = today_argentina()
    yesterday = (today - timedelta(days=1)).isoformat()
    today_iso = today.isoformat()
    in_three_days = (today + timedelta(days=3)).isoformat()

    supplier = client.post(
        "/api/v1/suppliers",
        headers=headers,
        json={"name": "Distribuidora Mayorista S.A."},
    ).json()

    overdue_item = client.post(
        "/api/v1/agenda",
        headers=headers,
        json={
            "title": "Cubrir eCheq #9912",
            "kind": "CHECK",
            "due_date": yesterday,
            "amount": "150000.00",
            "supplier_id": supplier["id"],
            "notes": "Banco Nación",
        },
    )
    assert overdue_item.status_code == 201
    overdue_id = overdue_item.json()["id"]
    assert overdue_item.json()["urgency"] == "OVERDUE"

    today_item = client.post(
        "/api/v1/agenda",
        headers=headers,
        json={
            "title": "Pagar factura luz depósito",
            "kind": "TAX_SERVICE",
            "due_date": today_iso,
            "amount": "45000.00",
        },
    )
    assert today_item.status_code == 201
    assert today_item.json()["urgency"] == "TODAY"

    upcoming_item = client.post(
        "/api/v1/agenda",
        headers=headers,
        json={
            "title": "Llamar por lista nueva",
            "kind": "TASK",
            "due_date": in_three_days,
        },
    )
    assert upcoming_item.status_code == 201
    assert upcoming_item.json()["urgency"] == "UPCOMING"

    overview = client.get("/api/v1/agenda", headers=headers).json()
    assert overview["overdue_count"] == 1
    assert overview["today_count"] == 1
    assert overview["upcoming_7d_count"] == 1
    assert Decimal(overview["pending_total_amount"]) == Decimal("195000.00")
    assert Decimal(overview["overdue_total_amount"]) == Decimal("150000.00")

    # Tablero Ejecutivo refleja vencidos y de hoy
    dash = client.get("/api/v1/system/dashboard", headers=headers).json()
    assert dash["agenda_overdue_count"] == 1
    assert dash["agenda_today_count"] == 1

    # Completar el cheque vencido
    done_resp = client.patch(
        f"/api/v1/agenda/{overdue_id}/completion",
        headers=headers,
        json={"is_completed": True},
    )
    assert done_resp.status_code == 200
    assert done_resp.json()["is_completed"] is True
    assert done_resp.json()["urgency"] == "COMPLETED"

    overview_after = client.get(
        "/api/v1/agenda",
        headers=headers,
        params={"include_completed": "false"},
    ).json()
    assert overview_after["overdue_count"] == 0
    assert overview_after["completed_count"] == 1
    assert len(overview_after["items"]) == 2
