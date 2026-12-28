"""Crear tabla system_settings para el módulo centralizado de Ajustes (#38).

Revision ID: 0010_system_settings_module
Revises: 0009_arca_wsfe_and_cae
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_system_settings_module"
down_revision: str | None = "0009_arca_wsfe_and_cae"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "system_settings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "company_name",
            sa.String(length=120),
            nullable=False,
            server_default="DistriCloud",
        ),
        sa.Column("company_phone", sa.String(length=60), nullable=True),
        sa.Column("company_address", sa.String(length=200), nullable=True),
        sa.Column("company_email", sa.String(length=255), nullable=True),
        sa.Column(
            "default_margin_percent",
            sa.Numeric(precision=8, scale=2),
            nullable=False,
            server_default="30.00",
        ),
        sa.Column("price_rounding_step", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "allow_negative_stock_delivery",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("default_min_stock_alert", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "default_order_initial_status",
            sa.String(length=20),
            nullable=False,
            server_default="DRAFT",
        ),
        sa.Column("sale_order_prefix", sa.String(length=10), nullable=False, server_default="S"),
        sa.Column(
            "purchase_order_prefix",
            sa.String(length=10),
            nullable=False,
            server_default="P",
        ),
        sa.Column(
            "hide_cancelled_orders_by_default",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("default_cash_account_id", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["default_cash_account_id"],
            ["cash_accounts.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("system_settings")
