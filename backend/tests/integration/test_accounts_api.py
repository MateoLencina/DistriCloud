"""Pruebas de integración end-to-end para Contactos 360°, FIFO y Notas de Crédito (#50)."""

from collections.abc import Generator
from decimal import Decimal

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
def accounts_client() -> Generator[tuple[TestClient, dict[str, str]]]:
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


def test_customer_fifo_payment_credit_note_restock_and_chronological_statement(
    accounts_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = accounts_client

    created_acc = client.post(
        "/api/v1/cash-accounts",
        headers=headers,
        json={"name": "Caja Principal", "account_type": "CASH"},
    ).json()
    caja_id = created_acc["id"]

    prod = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "code": "201",
            "name": "Yerba Mate 1kg",
            "initial_stock": 30,
            "cost_price_1": "2000.00",
            "sale_price": "3000.00",
        },
    ).json()

    cust = client.post(
        "/api/v1/customers",
        headers=headers,
        json={"name": "Kiosco San Martín", "city": "Concepción del Uruguay"},
    ).json()

    # Crear 2 pedidos de venta entregados: PV-1 ($6.000) y PV-2 ($9.000) -> Deuda total $15.000
    ord1 = client.post(
        "/api/v1/sale-orders",
        headers=headers,
        json={
            "customer_id": cust["id"],
            "initial_status": "CONFIRMED",
            "lines": [
                {
                    "product_id": prod["id"],
                    "quantity": 2,
                    "unit_price": "3000.00",
                    "discount_percent": "0",
                }
            ],
        },
    ).json()
    client.post(f"/api/v1/sale-orders/{ord1['id']}/deliver", headers=headers)

    ord2 = client.post(
        "/api/v1/sale-orders",
        headers=headers,
        json={
            "customer_id": cust["id"],
            "initial_status": "CONFIRMED",
            "lines": [
                {
                    "product_id": prod["id"],
                    "quantity": 3,
                    "unit_price": "3000.00",
                    "discount_percent": "0",
                }
            ],
        },
    ).json()
    client.post(f"/api/v1/sale-orders/{ord2['id']}/deliver", headers=headers)

    # Stock quedó en 30 - 2 - 3 = 25 unidades
    prods_after_sales = client.get("/api/v1/products", headers=headers).json()
    assert prods_after_sales[0]["current_stock"] == 25

    # 1. Cobro global a cuenta por $8.000 -> FIFO debe cancelar ord1 ($6.000) y dejar ord2 en $7.000
    fifo_resp = client.post(
        f"/api/v1/accounts/customers/{cust['id']}/fifo-payment",
        headers=headers,
        json={
            "cash_account_id": caja_id,
            "amount": "8000.00",
            "description": "Entrega efectivo repartidor",
        },
    )
    assert fifo_resp.status_code == 200
    fifo_data = fifo_resp.json()
    assert Decimal(fifo_data["applied_to_orders_amount"]) == Decimal("8000.00")
    assert Decimal(fifo_data["advance_credit_amount"]) == Decimal("0.00")
    assert len(fifo_data["allocations"]) == 2
    assert fifo_data["allocations"][0]["order_id"] == ord1["id"]
    assert fifo_data["allocations"][0]["payment_status_after"] == "PAID"
    assert fifo_data["allocations"][1]["order_id"] == ord2["id"]
    assert Decimal(fifo_data["allocations"][1]["remaining_after"]) == Decimal("7000.00")

    # 2. Emitir Nota de Crédito / Devolución de 1 unidad ($3.000) sobre ord2 con reingreso a stock
    cn_resp = client.post(
        "/api/v1/accounts/credit-notes",
        headers=headers,
        json={
            "order_type": "SALE",
            "customer_id": cust["id"],
            "sale_order_id": ord2["id"],
            "settlement_mode": "ACCOUNT_CREDIT",
            "restock_items": True,
            "reason": "Paquete devuelto en buen estado",
            "lines": [
                {
                    "product_id": prod["id"],
                    "quantity": 1,
                    "unit_amount": "3000.00",
                }
            ],
        },
    )
    assert cn_resp.status_code == 201
    cn_data = cn_resp.json()
    assert cn_data["credit_note_number"].startswith("NCV-")
    assert Decimal(cn_data["total_amount"]) == Decimal("3000.00")
    assert Decimal(cn_data["applied_to_debt_amount"]) == Decimal("3000.00")

    # Stock volvió a subir de 25 a 26 y Kardex registró SALE_RETURN
    prods_after_return = client.get("/api/v1/products", headers=headers).json()
    assert prods_after_return[0]["current_stock"] == 26
    kardex = client.get(
        f"/api/v1/products/{prod['id']}/stock-movements", headers=headers
    ).json()
    assert any(m["movement_type"] == "SALE_RETURN" and m["quantity_delta"] == 1 for m in kardex)

    # 3. Verificar Extracto Cronológico y Directorio 360° ($15.000 - $8.000 - $3.000 = $4.000)
    stmt_resp = client.get(
        f"/api/v1/accounts/customers/{cust['id']}/statement",
        headers=headers,
    )
    assert stmt_resp.status_code == 200
    statement = stmt_resp.json()
    assert Decimal(statement["total_debit"]) == Decimal("15000.00")
    assert Decimal(statement["total_credit"]) == Decimal("11000.00")
    assert Decimal(statement["closing_balance"]) == Decimal("4000.00")
    assert Decimal(statement["entries"][-1]["running_balance"]) == Decimal("4000.00")

    # 4. Devolución adicional del cliente con reembolso en efectivo desde Caja (CASH_REFUND)
    cn_cash = client.post(
        "/api/v1/accounts/credit-notes",
        headers=headers,
        json={
            "order_type": "SALE",
            "customer_id": cust["id"],
            "sale_order_id": ord1["id"],
            "settlement_mode": "CASH_REFUND",
            "cash_account_id": caja_id,
            "restock_items": False,
            "reason": "Bonificación devuelta en efectivo",
            "lines": [
                {
                    "product_id": prod["id"],
                    "quantity": 1,
                    "unit_amount": "1000.00",
                }
            ],
        },
    )
    assert cn_cash.status_code == 201
    assert Decimal(cn_cash.json()["cash_refund_amount"]) == Decimal("1000.00")

    dir_resp = client.get(
        "/api/v1/accounts/contacts?party_type=CUSTOMER&only_with_balance=true&search=San",
        headers=headers,
    )
    assert dir_resp.status_code == 200
    dir_data = dir_resp.json()
    assert Decimal(dir_data["total_receivable"]) == Decimal("4000.00")
    assert len(dir_data["items"]) == 1
    assert Decimal(dir_data["items"][0]["net_balance"]) == Decimal("4000.00")


def test_supplier_fifo_payment_cash_refund_and_advance_balance(
    accounts_client: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = accounts_client

    created_acc = client.post(
        "/api/v1/cash-accounts",
        headers=headers,
        json={"name": "Caja Principal", "account_type": "CASH"},
    ).json()
    caja_id = created_acc["id"]

    prod = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "code": "305",
            "name": "Detergente 750ml",
            "initial_stock": 20,
            "cost_price_1": "1000.00",
            "sale_price": "1500.00",
        },
    ).json()

    sup = client.post(
        "/api/v1/suppliers",
        headers=headers,
        json={"name": "Distribuidora Mayorista Sur", "city": "Gualeguaychú"},
    ).json()

    # Crear orden de compra por $10.000
    p_ord = client.post(
        "/api/v1/purchase-orders",
        headers=headers,
        json={
            "supplier_id": sup["id"],
            "initial_status": "CONFIRMED",
            "lines": [
                {
                    "product_id": prod["id"],
                    "quantity": 10,
                    "unit_cost": "1000.00",
                    "discount_percent": "0",
                }
            ],
        },
    ).json()
    client.post(f"/api/v1/purchase-orders/{p_ord['id']}/deliver", headers=headers)

    # Pago FIFO por $12.000 ($10.000 cancelan p_ord + $2.000 quedan como anticipo a favor)
    fifo_sup = client.post(
        f"/api/v1/accounts/suppliers/{sup['id']}/fifo-payment",
        headers=headers,
        json={
            "cash_account_id": caja_id,
            "amount": "12000.00",
            "description": "Transferencia con anticipo",
        },
    )
    assert fifo_sup.status_code == 200
    assert Decimal(fifo_sup.json()["applied_to_orders_amount"]) == Decimal("10000.00")
    assert Decimal(fifo_sup.json()["advance_credit_amount"]) == Decimal("2000.00")

    # Devolución al proveedor de 2 unidades ($2.000) con reintegro en efectivo a Caja (CASH_REFUND)
    cn_sup = client.post(
        "/api/v1/accounts/credit-notes",
        headers=headers,
        json={
            "order_type": "PURCHASE",
            "supplier_id": sup["id"],
            "purchase_order_id": p_ord["id"],
            "settlement_mode": "CASH_REFUND",
            "cash_account_id": caja_id,
            "restock_items": True,
            "reason": "Envases abollados devueltos con reintegro",
            "lines": [
                {
                    "product_id": prod["id"],
                    "quantity": 2,
                    "unit_amount": "1000.00",
                }
            ],
        },
    )
    assert cn_sup.status_code == 201
    assert cn_sup.json()["credit_note_number"].startswith("NCC-")

    # Stock: 20 inicial + 10 recepción - 2 devolución = 28
    prods_now = client.get("/api/v1/products", headers=headers).json()
    assert prods_now[0]["current_stock"] == 28

    # Extracto proveedor: $10.000 - $12.000 - $2.000 NCC + $2.000 reintegro = -$2.000 (a favor)
    sup_stmt = client.get(
        f"/api/v1/accounts/suppliers/{sup['id']}/statement",
        headers=headers,
    ).json()
    assert Decimal(sup_stmt["closing_balance"]) == Decimal("-2000.00")

    notes_list = client.get("/api/v1/accounts/credit-notes", headers=headers).json()
    assert len(notes_list) == 1
