"""Pruebas de integración end-to-end para las 8 mejoras operativas del Issue #62."""

import base64
from collections.abc import Generator
from datetime import datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, update
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.infrastructure.db.models  # noqa: F401
from app.application.services.auth_service import AuthService
from app.application.services.product_tabular_io import read_csv_grid
from app.core.config import get_settings
from app.domain.entities.promotions import ARGENTINA_TZ
from app.infrastructure.db.base import Base
from app.infrastructure.db.models.cash_models import CashMovementModel
from app.infrastructure.db.models.sales_models import SaleOrderModel
from app.infrastructure.db.session import get_db_session
from app.infrastructure.repositories.sqlalchemy_user_repository import SqlAlchemyUserRepository
from app.infrastructure.security.argon2_hasher import Argon2PasswordHasher
from app.infrastructure.security.jwt_token_provider import JwtTokenProvider
from app.main import create_app


@pytest.fixture
def refinements_client() -> Generator[tuple[TestClient, dict[str, str], sessionmaker[Session]]]:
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
        yield client, headers, testing_session_local


def test_subcategories_selective_export_margin_on_sale_and_minimal_invoice_default(
    refinements_client: tuple[TestClient, dict[str, str], sessionmaker[Session]],
) -> None:
    client, headers, _ = refinements_client

    # Plantilla predeterminada de facturas debe ser MINIMAL_PAPER
    settings = client.get("/api/v1/settings", headers=headers).json()
    assert settings["invoice_design"]["template_preset"] == "MINIMAL_PAPER"
    assert settings["invoice_design"]["show_signature_box"] is False
    assert settings["invoice_design"]["show_footer_legend"] is False

    # Categoría Padre -> Subcategorías ("Perfumería / Filos", "Perfumería / Higiene femenina")
    perf = client.post(
        "/api/v1/categories",
        headers=headers,
        json={"name": "Perfumería"},
    ).json()
    filos = client.post(
        "/api/v1/categories",
        headers=headers,
        json={"name": "Filos", "parent_id": perf["id"]},
    ).json()
    assert filos["full_name"] == "Perfumería / Filos"

    # Producto con Costo $700 y Venta $1000 -> Margen sobre Venta = 30.00%
    prod = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "code": "801",
            "name": "Máquina de afeitar x2",
            "category_id": filos["id"],
            "initial_stock": 12,
            "cost_price_1": "700.00",
            "margin_percent": "30.00",
        },
    ).json()
    assert Decimal(prod["sale_price"]) == Decimal("1000.00")
    assert Decimal(prod["margin_percent"]) == Decimal("30.00")
    assert prod["category_name"] == "Perfumería / Filos"

    # Filtrar por la categoría padre "Perfumería" incluye los productos de "Filos"
    by_parent = client.get(
        "/api/v1/products",
        headers=headers,
        params={"category_id": perf["id"]},
    ).json()
    assert len(by_parent) == 1
    assert by_parent[0]["id"] == prod["id"]

    # Exportar eligiendo únicamente Código, Nombre, Subcategoría y Precio de venta
    exp_resp = client.get(
        "/api/v1/products/export",
        headers=headers,
        params={"format": "csv", "fields": "code,name,subcategory,sale_price"},
    )
    assert exp_resp.status_code == 200
    grid = read_csv_grid(exp_resp.content)
    assert grid[0] == ["Código", "Nombre", "Subcategoría", "Precio de venta"]
    assert grid[1][0] == "801"
    assert grid[1][2] == "Filos"
    assert Decimal(grid[1][3]) == Decimal("1000.00")


def test_contacts_io_promo_lines_expense_refund_and_delivery_date_income_control(
    refinements_client: tuple[TestClient, dict[str, str], sessionmaker[Session]],
) -> None:
    client, headers, session_factory = refinements_client

    # 1) Importar y exportar Contactos distinguiendo Cliente vs Proveedor
    csv_text = (
        "Tipo,Nombre,Ciudad,Teléfono\n"
        "Cliente,Kiosco Belgrano,Concepción del Uruguay,3442-111222\n"
        "Proveedor,Mayorista Litoral,Paraná,343-444555\n"
    )
    imp_resp = client.post(
        "/api/v1/accounts/contacts/import",
        headers=headers,
        json={
            "filename": "contactos.csv",
            "content_base64": base64.b64encode(csv_text.encode("utf-8")).decode("ascii"),
            "default_party_type": "CUSTOMER",
            "update_existing": True,
        },
    )
    assert imp_resp.status_code == 200
    imp_data = imp_resp.json()
    assert imp_data["customers_created"] == 1
    assert imp_data["suppliers_created"] == 1

    exp_contacts = client.get(
        "/api/v1/accounts/contacts/export",
        headers=headers,
        params={"format": "csv", "party_type": "ALL"},
    )
    assert exp_contacts.status_code == 200
    c_grid = read_csv_grid(exp_contacts.content)
    assert c_grid[0][0] == "Tipo"
    types_exported = {row[0] for row in c_grid[1:] if row}
    assert {"Cliente", "Proveedor"} <= types_exported

    # 2) Eliminar gasto devuelve dinero a la Caja
    caja = client.post(
        "/api/v1/cash-accounts",
        headers=headers,
        json={"name": "Caja Principal", "account_type": "CASH"},
    ).json()
    client.post(
        "/api/v1/cash-movements/incomes",
        headers=headers,
        json={"cash_account_id": caja["id"], "amount": "20000.00", "description": "Inicial"},
    )
    exp_cats = client.get("/api/v1/expense-categories", headers=headers).json()
    exp_mov = client.post(
        "/api/v1/cash-movements/expenses",
        headers=headers,
        json={
            "cash_account_id": caja["id"],
            "expense_category_id": exp_cats[0]["id"],
            "amount": "4500.00",
            "description": "Flete cargado por error",
        },
    ).json()
    accs_mid = client.get("/api/v1/cash-accounts", headers=headers).json()
    assert Decimal(accs_mid[0]["current_balance"]) == Decimal("15500.00")

    del_exp = client.delete(
        f"/api/v1/cash-movements/{exp_mov['id']}",
        headers=headers,
    )
    assert del_exp.status_code == 204
    accs_after = client.get("/api/v1/cash-accounts", headers=headers).json()
    assert Decimal(accs_after[0]["current_balance"]) == Decimal("20000.00")

    # 3) Pedido con línea promocional + Fecha de registro 02/01 y entrega 04/01
    cust = client.get("/api/v1/customers", headers=headers).json()[0]
    prod = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "code": "100",
            "name": "Actron 400",
            "initial_stock": 20,
            "cost_price_1": "2100.00",
            "sale_price": "3500.00",
        },
    ).json()

    # 10 u. x $3500 = $35.000 - Promo 10% (-$3.500) = $31.500 (Costo $21.000 -> Margen 33.33%)
    order = client.post(
        "/api/v1/sale-orders",
        headers=headers,
        json={
            "customer_id": cust["id"],
            "lines": [
                {"product_id": prod["id"], "quantity": 10, "unit_price": "3500.00"},
                {
                    "is_promo_line": True,
                    "description": "Promo 10% OFF superando $30.000",
                    "quantity": 1,
                    "unit_price": "-3500.00",
                },
            ],
        },
    ).json()
    assert Decimal(order["total_amount"]) == Decimal("31500.00")
    assert Decimal(order["margin_percent"]) == Decimal("33.33")

    # Simular que el pedido se registró (y pagó) el 02/01/2027 y se entregó el 04/01/2027
    client.post(
        f"/api/v1/sale-orders/{order['id']}/payments",
        headers=headers,
        json={"cash_account_id": caja["id"], "amount": "31500.00"},
    )
    client.post(f"/api/v1/sale-orders/{order['id']}/deliver", headers=headers)

    # La línea promo NO debe descontar stock extra (20 - 10 = 10)
    prod_after = client.get(f"/api/v1/products/{prod['id']}", headers=headers).json()
    assert prod_after["current_stock"] == 10

    from uuid import UUID

    oid = UUID(order["id"])
    jan_10 = datetime(2027, 1, 10, 11, 0, tzinfo=ARGENTINA_TZ)
    jan_12 = datetime(2027, 1, 12, 15, 0, tzinfo=ARGENTINA_TZ)
    with session_factory() as db:
        db.execute(
            update(SaleOrderModel)
            .where(SaleOrderModel.id == oid)
            .values(created_at=jan_10, delivered_at=jan_12)
        )
        db.execute(
            update(CashMovementModel)
            .where(CashMovementModel.sale_order_id == oid)
            .values(occurred_at=jan_10)
        )
        db.commit()

    # Al consultar Informes del 10/01 no debe figurar ese ingreso; al consultar el 12/01 sí
    rep_jan_10 = client.get(
        "/api/v1/reports/management",
        headers=headers,
        params={"start_date": "2027-01-10", "end_date": "2027-01-10"},
    ).json()
    assert Decimal(rep_jan_10["profit"]["delivered_sales_revenue"]) == Decimal("0.00")
    assert Decimal(rep_jan_10["cash_flow"]["period_inflows"]) == Decimal("0.00")

    rep_jan_12 = client.get(
        "/api/v1/reports/management",
        headers=headers,
        params={"start_date": "2027-01-12", "end_date": "2027-01-12"},
    ).json()
    assert Decimal(rep_jan_12["profit"]["delivered_sales_revenue"]) == Decimal("31500.00")
    assert Decimal(rep_jan_12["cash_flow"]["period_inflows"]) == Decimal("31500.00")
