"""Agregar order_number correlativo (P00001 / S00001) en compras y ventas (#15).

Revision ID: 0007_order_numbers_and_draft
Revises: 0006_sales_and_discounts
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_order_numbers_and_draft"
down_revision: str | None = "0006_sales_and_discounts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _backfill_order_numbers(table_name: str, prefix: str) -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text(f"SELECT id FROM {table_name} ORDER BY created_at ASC, id ASC")
    ).fetchall()
    for idx, row in enumerate(rows, start=1):
        bind.execute(
            sa.text(f"UPDATE {table_name} SET order_number = :num WHERE id = :oid"),
            {"num": f"{prefix}{idx:05d}", "oid": row[0]},
        )


def upgrade() -> None:
    with op.batch_alter_table("purchase_orders") as batch_op:
        batch_op.add_column(sa.Column("order_number", sa.String(length=24), nullable=True))

    _backfill_order_numbers("purchase_orders", "P")

    with op.batch_alter_table("purchase_orders") as batch_op:
        batch_op.alter_column(
            "order_number",
            existing_type=sa.String(length=24),
            nullable=False,
        )
        batch_op.create_index(
            "ix_purchase_orders_order_number",
            ["order_number"],
            unique=True,
        )

    with op.batch_alter_table("sale_orders") as batch_op:
        batch_op.add_column(sa.Column("order_number", sa.String(length=24), nullable=True))

    _backfill_order_numbers("sale_orders", "S")

    with op.batch_alter_table("sale_orders") as batch_op:
        batch_op.alter_column(
            "order_number",
            existing_type=sa.String(length=24),
            nullable=False,
        )
        batch_op.create_index(
            "ix_sale_orders_order_number",
            ["order_number"],
            unique=True,
        )


def downgrade() -> None:
    with op.batch_alter_table("sale_orders") as batch_op:
        batch_op.drop_index("ix_sale_orders_order_number")
        batch_op.drop_column("order_number")

    with op.batch_alter_table("purchase_orders") as batch_op:
        batch_op.drop_index("ix_purchase_orders_order_number")
        batch_op.drop_column("order_number")
