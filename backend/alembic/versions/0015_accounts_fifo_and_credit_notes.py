"""Crear tablas credit_notes y credit_note_lines y referencias de contacto en cash_movements (#50).

Revision ID: 0015_accounts_credit_notes
Revises: 0014_party_city_field
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015_accounts_credit_notes"
down_revision: str | None = "0014_party_city_field"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("cash_movements", sa.Column("customer_id", sa.Uuid(), nullable=True))
    op.add_column("cash_movements", sa.Column("supplier_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_cash_movements_customer_id",
        "cash_movements",
        "customers",
        ["customer_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_cash_movements_supplier_id",
        "cash_movements",
        "suppliers",
        ["supplier_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_cash_movements_customer_id", "cash_movements", ["customer_id"])
    op.create_index("ix_cash_movements_supplier_id", "cash_movements", ["supplier_id"])

    op.create_table(
        "credit_notes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("credit_note_number", sa.String(length=24), nullable=False),
        sa.Column("order_type", sa.String(length=16), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=True),
        sa.Column("supplier_id", sa.Uuid(), nullable=True),
        sa.Column("sale_order_id", sa.Uuid(), nullable=True),
        sa.Column("purchase_order_id", sa.Uuid(), nullable=True),
        sa.Column("settlement_mode", sa.String(length=24), nullable=False),
        sa.Column(
            "restock_items",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("total_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column(
            "applied_to_debt_amount",
            sa.Numeric(precision=12, scale=2),
            nullable=False,
            server_default="0.00",
        ),
        sa.Column(
            "cash_refund_amount",
            sa.Numeric(precision=12, scale=2),
            nullable=False,
            server_default="0.00",
        ),
        sa.Column("cash_account_id", sa.Uuid(), nullable=True),
        sa.Column("reason", sa.String(length=255), nullable=True),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["sale_order_id"], ["sale_orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["purchase_order_id"], ["purchase_orders.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["cash_account_id"], ["cash_accounts.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("credit_note_number"),
    )
    op.create_index(
        "ix_credit_notes_credit_note_number", "credit_notes", ["credit_note_number"]
    )
    op.create_index("ix_credit_notes_order_type", "credit_notes", ["order_type"])
    op.create_index("ix_credit_notes_customer_id", "credit_notes", ["customer_id"])
    op.create_index("ix_credit_notes_supplier_id", "credit_notes", ["supplier_id"])
    op.create_index("ix_credit_notes_sale_order_id", "credit_notes", ["sale_order_id"])
    op.create_index(
        "ix_credit_notes_purchase_order_id", "credit_notes", ["purchase_order_id"]
    )

    op.create_table(
        "credit_note_lines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("credit_note_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column(
            "unit_cost_snapshot",
            sa.Numeric(precision=12, scale=2),
            nullable=False,
            server_default="0.00",
        ),
        sa.ForeignKeyConstraint(
            ["credit_note_id"], ["credit_notes.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_credit_note_lines_credit_note_id", "credit_note_lines", ["credit_note_id"]
    )
    op.create_index(
        "ix_credit_note_lines_product_id", "credit_note_lines", ["product_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_credit_note_lines_product_id", table_name="credit_note_lines")
    op.drop_index("ix_credit_note_lines_credit_note_id", table_name="credit_note_lines")
    op.drop_table("credit_note_lines")

    op.drop_index("ix_credit_notes_purchase_order_id", table_name="credit_notes")
    op.drop_index("ix_credit_notes_sale_order_id", table_name="credit_notes")
    op.drop_index("ix_credit_notes_supplier_id", table_name="credit_notes")
    op.drop_index("ix_credit_notes_customer_id", table_name="credit_notes")
    op.drop_index("ix_credit_notes_order_type", table_name="credit_notes")
    op.drop_index("ix_credit_notes_credit_note_number", table_name="credit_notes")
    op.drop_table("credit_notes")

    op.drop_index("ix_cash_movements_supplier_id", table_name="cash_movements")
    op.drop_index("ix_cash_movements_customer_id", table_name="cash_movements")
    op.drop_constraint("fk_cash_movements_supplier_id", "cash_movements", type_="foreignkey")
    op.drop_constraint("fk_cash_movements_customer_id", "cash_movements", type_="foreignkey")
    op.drop_column("cash_movements", "supplier_id")
    op.drop_column("cash_movements", "customer_id")
