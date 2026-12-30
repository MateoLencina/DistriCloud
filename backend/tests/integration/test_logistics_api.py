"""Pruebas de integración end-to-end para Logística: Picking, Hoja de Ruta e Inventario (#58)."""

from collections.abc import Generator
from decimal import Decimal
from uuid import uuid4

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
def logistics_client() -> Generator[tuple[TestClient, dict[str, str]]]:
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


def test_picking_sheet_consolidates_products_detects_shortages_and_sorts_naturally(
    logistics_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = logistics_client

    cat_comestibles = client.post(
        "/api/v1/categories",
        headers=headers,
        json={"name": "Comestibles"},
    ).json()

    prod_201 = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "code": "201",
            "name": "Yerba 1kg",
            "category_id": cat_comestibles["id"],
            "initial_stock": 10,
            "cost_price_1": "2000.00",
            "sale_price": "3000.00",
        },
    ).json()

    prod_1005 = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "code": "1005",
            "name": "Beldent Menta",
            "category_id": cat_comestibles["id"],
            "initial_stock": 5,
            "cost_price_1": "500.00",
            "sale_price": "800.00",
        },
    ).json()

    cust_a = client.post(
        "/api/v1/customers",
        headers=headers,
        json={"name": "Kiosco Centro", "city": "Concepción del Uruguay"},
    ).json()
    cust_b = client.post(
        "/api/v1/customers",
        headers=headers,
        json={"name": "Despensa Norte", "city": "Colón"},
    ).json()

    order_1 = client.post(
        "/api/v1/sale-orders",
        headers=headers,
        json={
            "customer_id": cust_a["id"],
            "confirm_immediately": True,
            "lines": [
                {"product_id": prod_1005["id"], "quantity": 4, "unit_price": "800.00"},
                {"product_id": prod_201["id"], "quantity": 6, "unit_price": "3000.00"},
            ],
        },
    ).json()

    order_2 = client.post(
        "/api/v1/sale-orders",
        headers=headers,
        json={
            "customer_id": cust_b["id"],
            "confirm_immediately": True,
            "lines": [
                {"product_id": prod_1005["id"], "quantity": 3, "unit_price": "800.00"},
                {"product_id": prod_201["id"], "quantity": 2, "unit_price": "3000.00"},
            ],
        },
    ).json()

    resp = client.post(
        "/api/v1/logistics/picking-sheet",
        headers=headers,
        json={"sale_order_ids": [order_1["id"], order_2["id"]]},
    )
    assert resp.status_code == 200
    sheet = resp.json()
    assert sheet["orders_count"] == 2
    assert sheet["distinct_products_count"] == 2
    assert sheet["total_units"] == 15
    assert sheet["shortage_products_count"] == 1

    # Orden natural numérico: código 201 debe ir antes que 1005
    first_item, second_item = sheet["items"]
    assert first_item["product_code"] == "201"
    assert first_item["total_quantity"] == 8
    assert first_item["current_stock"] == 10
    assert first_item["projected_remaining_stock"] == 2
    assert first_item["has_stock_shortage"] is False
    assert len(first_item["allocations"]) == 2

    assert second_item["product_code"] == "1005"
    assert second_item["total_quantity"] == 7
    assert second_item["current_stock"] == 5
    assert second_item["projected_remaining_stock"] == -2
    assert second_item["has_stock_shortage"] is True
    assert second_item["shortage_quantity"] == 2

    # Un pedido cancelado no puede entrar al picking
    cancelled = client.post(
        "/api/v1/sale-orders",
        headers=headers,
        json={
            "customer_id": cust_a["id"],
            "lines": [{"product_id": prod_201["id"], "quantity": 1, "unit_price": "3000.00"}],
        },
    ).json()
    client.post(f"/api/v1/sale-orders/{cancelled['id']}/cancel", headers=headers)

    bad_resp = client.post(
        "/api/v1/logistics/picking-sheet",
        headers=headers,
        json={"sale_order_ids": [cancelled["id"]]},
    )
    assert bad_resp.status_code == 422


def test_route_sheet_groups_by_city_and_reports_previous_and_current_balances(
    logistics_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = logistics_client

    prod = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "code": "300",
            "name": "Detergente 750ml",
            "initial_stock": 50,
            "cost_price_1": "1000.00",
            "sale_price": "1500.00",
        },
    ).json()

    cust_cdu = client.post(
        "/api/v1/customers",
        headers=headers,
        json={
            "name": "Autoservicio El Sol",
            "city": "Concepción del Uruguay",
            "address": "9 de Julio 850",
            "phone": "3442-551122",
        },
    ).json()
    cust_no_city = client.post(
        "/api/v1/customers",
        headers=headers,
        json={"name": "Kiosco Ruta 14", "address": "Km 124"},
    ).json()

    # Factura previa impaga del mismo cliente ($3,000 de deuda anterior)
    older_order = client.post(
        "/api/v1/sale-orders",
        headers=headers,
        json={
            "customer_id": cust_cdu["id"],
            "confirm_immediately": True,
            "lines": [{"product_id": prod["id"], "quantity": 2, "unit_price": "1500.00"}],
        },
    ).json()
    client.post(f"/api/v1/sale-orders/{older_order['id']}/deliver", headers=headers)

    # Nuevos pedidos para la hoja de ruta de hoy
    route_order_1 = client.post(
        "/api/v1/sale-orders",
        headers=headers,
        json={
            "customer_id": cust_cdu["id"],
            "confirm_immediately": True,
            "notes": "Entregar antes de las 13hs",
            "lines": [{"product_id": prod["id"], "quantity": 4, "unit_price": "1500.00"}],
        },
    ).json()
    route_order_2 = client.post(
        "/api/v1/sale-orders",
        headers=headers,
        json={
            "customer_id": cust_no_city["id"],
            "confirm_immediately": True,
            "lines": [{"product_id": prod["id"], "quantity": 1, "unit_price": "1500.00"}],
        },
    ).json()

    resp = client.post(
        "/api/v1/logistics/route-sheet",
        headers=headers,
        json={"sale_order_ids": [route_order_2["id"], route_order_1["id"]]},
    )
    assert resp.status_code == 200
    route = resp.json()
    assert route["orders_count"] == 2
    assert route["cities_count"] == 2
    assert route["total_units"] == 5
    assert Decimal(route["total_to_collect"]) == Decimal("7500.00")
    assert len(route["undelivered_order_ids"]) == 2

    # Las ciudades con nombre van primero y "Sin ciudad especificada" queda al final
    first_group, second_group = route["city_groups"]
    assert first_group["city"] == "Concepción del Uruguay"
    stop_cdu = first_group["stops"][0]
    assert stop_cdu["address"] == "9 de Julio 850"
    assert stop_cdu["phone"] == "3442-551122"
    assert Decimal(stop_cdu["amount_to_collect"]) == Decimal("6000.00")
    assert Decimal(stop_cdu["customer_previous_balance"]) == Decimal("3000.00")
    assert Decimal(stop_cdu["customer_total_account_balance"]) == Decimal("9000.00")

    assert second_group["city"] == "Sin ciudad especificada"


def test_physical_inventory_adjusts_differences_atomically_and_records_kardex(
    logistics_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = logistics_client

    prod_neg = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "code": "401",
            "name": "Gaseosa Cola 2.25L",
            "initial_stock": 0,
            "cost_price_1": "1800.00",
            "sale_price": "2600.00",
        },
    ).json()
    adj_resp = client.post(
        f"/api/v1/products/{prod_neg['id']}/stock-adjustments",
        headers=headers,
        json={"quantity_delta": -4, "notes": "Venta con stock en negativo"},
    )
    assert adj_resp.status_code == 200
    prod_shrink = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "code": "402",
            "name": "Agua Mineral 2L",
            "initial_stock": 20,
            "cost_price_1": "900.00",
            "sale_price": "1400.00",
        },
    ).json()
    prod_same = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "code": "403",
            "name": "Jugo Naranja 1L",
            "initial_stock": 12,
            "cost_price_1": "1100.00",
            "sale_price": "1700.00",
        },
    ).json()

    resp = client.post(
        "/api/v1/logistics/physical-inventory",
        headers=headers,
        json={
            "notes": "Recuento general fin de mes",
            "items": [
                {"product_id": prod_neg["id"], "counted_stock": 11},
                {"product_id": prod_shrink["id"], "counted_stock": 18},
                {"product_id": prod_same["id"], "counted_stock": 12},
            ],
        },
    )
    assert resp.status_code == 200
    result = resp.json()
    assert result["submitted_count"] == 3
    assert result["adjusted_count"] == 2
    assert result["unchanged_count"] == 1
    # +15 unidades (-4 -> 11) y -2 unidades (20 -> 18) => +13 neto
    assert result["net_units_delta"] == 13
    # Impacto valorizado: (15 * 1800) + (-2 * 900) = 27000 - 1800 = 25200.00
    assert Decimal(result["net_valuation_impact"]) == Decimal("25200.00")

    products_after = {
        p["id"]: p for p in client.get("/api/v1/products", headers=headers).json()
    }
    assert products_after[prod_neg["id"]]["current_stock"] == 11
    assert products_after[prod_shrink["id"]]["current_stock"] == 18
    assert products_after[prod_same["id"]]["current_stock"] == 12

    kardex = client.get(
        f"/api/v1/products/{prod_neg['id']}/stock-movements",
        headers=headers,
    ).json()
    assert kardex[0]["movement_type"] == "MANUAL_ADJUSTMENT"
    assert kardex[0]["quantity_delta"] == 15
    assert kardex[0]["resulting_stock"] == 11
    assert "Recuento general fin de mes" in kardex[0]["notes"]

    # Duplicados y producto inexistente
    dup_resp = client.post(
        "/api/v1/logistics/physical-inventory",
        headers=headers,
        json={
            "items": [
                {"product_id": prod_same["id"], "counted_stock": 10},
                {"product_id": prod_same["id"], "counted_stock": 9},
            ]
        },
    )
    assert dup_resp.status_code == 422

    missing_resp = client.post(
        "/api/v1/logistics/physical-inventory",
        headers=headers,
        json={"items": [{"product_id": str(uuid4()), "counted_stock": 5}]},
    )
    assert missing_resp.status_code == 404
