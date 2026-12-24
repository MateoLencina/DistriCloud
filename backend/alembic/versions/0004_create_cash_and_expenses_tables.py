"""Crear tablas cash_accounts, expense_categories y cash_movements (HU-06, RF-12, RF-13).

Revision ID: 0004_cash_and_expenses
Revises: 0003_optional_product_category
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_cash_and_expenses"
down_revision: str | None = "0003_optional_product_category"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "cash_accounts",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("account_type", sa.String(length=32), nullable=False),
        sa.Column("current_balance", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_cash_accounts_name", "cash_accounts", ["name"], unique=True)

    op.create_table(
        "expense_categories",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_expense_categories_name", "expense_categories", ["name"], unique=True)

    op.create_table(
        "cash_movements",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("cash_account_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("movement_type", sa.String(length=32), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("resulting_balance", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("expense_category_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("created_by_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["cash_account_id"], ["cash_accounts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["expense_category_id"], ["expense_categories.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_cash_movements_cash_account_id", "cash_movements", ["cash_account_id"], unique=False
    )
    op.create_index(
        "ix_cash_movements_expense_category_id",
        "cash_movements",
        ["expense_category_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_cash_movements_expense_category_id", table_name="cash_movements")
    op.drop_index("ix_cash_movements_cash_account_id", table_name="cash_movements")
    op.drop_table("cash_movements")
    op.drop_index("ix_expense_categories_name", table_name="expense_categories")
    op.drop_table("expense_categories")
    op.drop_index("ix_cash_accounts_name", table_name="cash_accounts")
    op.drop_table("cash_accounts")
