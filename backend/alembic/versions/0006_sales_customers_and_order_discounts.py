"""Crear tablas customers, sale_orders, sale_order_lines y descuentos en compras (#11).

Revision ID: 0006_sales_and_discounts
Revises: 0005_suppliers_and_purchases
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_sales_and_discounts"
down_revision: str | None = "0005_suppliers_and_purchases"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("purchase_orders") as batch_op:
        batch_op.add_column(
            sa.Column(
                "subtotal_amount",
                sa.Numeric(precision=12, scale=2),
                nullable=False,
                server_default="0.00",
            )
        )
        batch_op.add_column(
            sa.Column(
                "global_discount_percent",
                sa.Numeric(precision=6, scale=2),
                nullable=False,
                server_default="0.00",
            )
        )
        batch_op.add_column(
            sa.Column(
                "global_discount_amount",
                sa.Numeric(precision=12, scale=2),
                nullable=False,
                server_default="0.00",
            )
        )
        batch_op.add_column(
            sa.Column(
                "discount_amount",
                sa.Numeric(precision=12, scale=2),
                nullable=False,
                server_default="0.00",
            )
        )

    op.execute("UPDATE purchase_orders SET subtotal_amount = total_amount")

    with op.batch_alter_table("purchase_order_lines") as batch_op:
        batch_op.add_column(
            sa.Column(
                "discount_percent",
                sa.Numeric(precision=6, scale=2),
                nullable=False,
                server_default="0.00",
            )
        )

    op.create_table(
        "customers",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("address", sa.String(length=200), nullable=True),
        sa.Column("phone", sa.String(length=60), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_customers_name", "customers", ["name"], unique=True)

    op.create_table(
        "sale_orders",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("delivery_status", sa.String(length=32), nullable=False),
        sa.Column("subtotal_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("global_discount_percent", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("global_discount_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("discount_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("total_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("paid_amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column("created_by_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_sale_orders_customer_id", "sale_orders", ["customer_id"], unique=False)

    op.create_table(
        "sale_order_lines",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sale_order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("discount_percent", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("unit_cost_snapshot", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["sale_order_id"], ["sale_orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_sale_order_lines_sale_order_id", "sale_order_lines", ["sale_order_id"], unique=False
    )
    op.create_index(
        "ix_sale_order_lines_product_id", "sale_order_lines", ["product_id"], unique=False
    )

    with op.batch_alter_table("cash_movements") as batch_op:
        batch_op.add_column(sa.Column("sale_order_id", sa.Uuid(as_uuid=True), nullable=True))
        batch_op.create_index(
            "ix_cash_movements_sale_order_id", ["sale_order_id"], unique=False
        )
        batch_op.create_foreign_key(
            "fk_cash_movements_sale_order_id",
            "sale_orders",
            ["sale_order_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("cash_movements") as batch_op:
        batch_op.drop_constraint("fk_cash_movements_sale_order_id", type_="foreignkey")
        batch_op.drop_index("ix_cash_movements_sale_order_id")
        batch_op.drop_column("sale_order_id")

    op.drop_index("ix_sale_order_lines_product_id", table_name="sale_order_lines")
    op.drop_index("ix_sale_order_lines_sale_order_id", table_name="sale_order_lines")
    op.drop_table("sale_order_lines")
    op.drop_index("ix_sale_orders_customer_id", table_name="sale_orders")
    op.drop_table("sale_orders")
    op.drop_index("ix_customers_name", table_name="customers")
    op.drop_table("customers")

    with op.batch_alter_table("purchase_order_lines") as batch_op:
        batch_op.drop_column("discount_percent")

    with op.batch_alter_table("purchase_orders") as batch_op:
        batch_op.drop_column("discount_amount")
        batch_op.drop_column("global_discount_amount")
        batch_op.drop_column("global_discount_percent")
        batch_op.drop_column("subtotal_amount")
