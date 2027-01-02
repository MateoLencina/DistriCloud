"""Crear tablas price_lists y agenda_items y columna price_list_id en customers (#60).

Revision ID: 0017_pos_pricelists_and_agenda
Revises: 0016_dynamic_cash_accounts
Create Date: 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017_pos_pricelists_and_agenda"
down_revision: str | None = "0016_dynamic_cash_accounts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "price_lists",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column(
            "adjustment_percent",
            sa.Numeric(precision=7, scale=2),
            nullable=False,
            server_default=sa.text("0.00"),
        ),
        sa.Column(
            "round_commercial",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("notes", sa.String(length=240), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_price_lists_name", "price_lists", ["name"], unique=True)

    op.add_column("customers", sa.Column("price_list_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_customers_price_list_id",
        "customers",
        "price_lists",
        ["price_list_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_customers_price_list_id", "customers", ["price_list_id"])

    op.create_table(
        "agenda_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("customer_id", sa.Uuid(), nullable=True),
        sa.Column("supplier_id", sa.Uuid(), nullable=True),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column(
            "is_completed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agenda_items_kind", "agenda_items", ["kind"])
    op.create_index("ix_agenda_items_due_date", "agenda_items", ["due_date"])
    op.create_index("ix_agenda_items_customer_id", "agenda_items", ["customer_id"])
    op.create_index("ix_agenda_items_supplier_id", "agenda_items", ["supplier_id"])
    op.create_index("ix_agenda_items_is_completed", "agenda_items", ["is_completed"])


def downgrade() -> None:
    op.drop_index("ix_agenda_items_is_completed", table_name="agenda_items")
    op.drop_index("ix_agenda_items_supplier_id", table_name="agenda_items")
    op.drop_index("ix_agenda_items_customer_id", table_name="agenda_items")
    op.drop_index("ix_agenda_items_due_date", table_name="agenda_items")
    op.drop_index("ix_agenda_items_kind", table_name="agenda_items")
    op.drop_table("agenda_items")

    op.drop_index("ix_customers_price_list_id", table_name="customers")
    op.drop_constraint("fk_customers_price_list_id", "customers", type_="foreignkey")
    op.drop_column("customers", "price_list_id")

    op.drop_index("ix_price_lists_name", table_name="price_lists")
    op.drop_table("price_lists")
