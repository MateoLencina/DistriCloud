"""Agregar módulo fiscal argentino opcional: fiscal_profiles, CUIT/IVA y tipos A/B/C/X (#23).

Revision ID: 0008_optional_fiscal_module
Revises: 0007_order_numbers_and_draft
Create Date: 2026-12-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_optional_fiscal_module"
down_revision: str | None = "0007_order_numbers_and_draft"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "fiscal_profiles",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("is_fiscal_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("business_name", sa.String(length=160), nullable=True),
        sa.Column("cuit", sa.String(length=20), nullable=True),
        sa.Column(
            "tax_condition",
            sa.String(length=32),
            nullable=False,
            server_default="MONOTRIBUTO",
        ),
        sa.Column("point_of_sale", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("gross_income_number", sa.String(length=60), nullable=True),
        sa.Column("fiscal_address", sa.String(length=220), nullable=True),
        sa.Column("activity_start_date", sa.Date(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    with op.batch_alter_table("products") as batch_op:
        batch_op.add_column(
            sa.Column(
                "vat_rate",
                sa.Numeric(precision=5, scale=2),
                nullable=False,
                server_default="21.00",
            )
        )

    with op.batch_alter_table("customers") as batch_op:
        batch_op.add_column(sa.Column("tax_id", sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column("tax_condition", sa.String(length=32), nullable=True))

    with op.batch_alter_table("suppliers") as batch_op:
        batch_op.add_column(sa.Column("tax_id", sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column("tax_condition", sa.String(length=32), nullable=True))

    with op.batch_alter_table("purchase_orders") as batch_op:
        batch_op.add_column(
            sa.Column(
                "invoice_type",
                sa.String(length=16),
                nullable=False,
                server_default="X",
            )
        )

    with op.batch_alter_table("purchase_order_lines") as batch_op:
        batch_op.add_column(
            sa.Column(
                "vat_rate",
                sa.Numeric(precision=5, scale=2),
                nullable=False,
                server_default="21.00",
            )
        )

    with op.batch_alter_table("sale_orders") as batch_op:
        batch_op.add_column(
            sa.Column(
                "invoice_type",
                sa.String(length=16),
                nullable=False,
                server_default="X",
            )
        )
        batch_op.add_column(sa.Column("cae", sa.String(length=24), nullable=True))
        batch_op.add_column(sa.Column("cae_due_date", sa.Date(), nullable=True))

    with op.batch_alter_table("sale_order_lines") as batch_op:
        batch_op.add_column(
            sa.Column(
                "vat_rate",
                sa.Numeric(precision=5, scale=2),
                nullable=False,
                server_default="21.00",
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("sale_order_lines") as batch_op:
        batch_op.drop_column("vat_rate")

    with op.batch_alter_table("sale_orders") as batch_op:
        batch_op.drop_column("cae_due_date")
        batch_op.drop_column("cae")
        batch_op.drop_column("invoice_type")

    with op.batch_alter_table("purchase_order_lines") as batch_op:
        batch_op.drop_column("vat_rate")

    with op.batch_alter_table("purchase_orders") as batch_op:
        batch_op.drop_column("invoice_type")

    with op.batch_alter_table("suppliers") as batch_op:
        batch_op.drop_column("tax_condition")
        batch_op.drop_column("tax_id")

    with op.batch_alter_table("customers") as batch_op:
        batch_op.drop_column("tax_condition")
        batch_op.drop_column("tax_id")

    with op.batch_alter_table("products") as batch_op:
        batch_op.drop_column("vat_rate")

    op.drop_table("fiscal_profiles")
