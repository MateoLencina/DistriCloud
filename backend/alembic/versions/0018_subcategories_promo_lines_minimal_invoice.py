"""Subcategorías, líneas promocionales en ventas, margen s/venta y factura minimalista (#62).

Revision ID: 0018_commercial_refinements
Revises: 0017_pos_pricelists_and_agenda
Create Date: 2027-01-01
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018_commercial_refinements"
down_revision: str | None = "0017_pos_pricelists_and_agenda"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Subcategorías jerárquicas en categories
    op.add_column("categories", sa.Column("parent_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_categories_parent_id",
        "categories",
        "categories",
        ["parent_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_categories_parent_id", "categories", ["parent_id"])
    op.drop_index("ix_categories_name", table_name="categories")
    op.create_index("ix_categories_name", "categories", ["name"], unique=False)

    # 2. Líneas promocionales editables/eliminables en sale_order_lines
    op.alter_column(
        "sale_order_lines",
        "product_id",
        existing_type=sa.Uuid(),
        nullable=True,
    )
    op.add_column(
        "sale_order_lines",
        sa.Column("description", sa.String(length=180), nullable=True),
    )
    op.add_column(
        "sale_order_lines",
        sa.Column(
            "is_promo_line",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )

    # 3. Normalizar margin_percent existente en products para reflejar margen s/Precio de Venta
    op.execute(
        "UPDATE products "
        "SET margin_percent = CASE "
        "WHEN sale_price > cost_price_1 "
        "THEN ROUND(((sale_price - cost_price_1) / sale_price) * 100.0, 2) "
        "ELSE 0.00 END "
        "WHERE sale_price > 0"
    )

    # 4. Actualizar diseño predeterminado de facturas a MINIMAL_PAPER (ahorro de papel)
    conn = op.get_bind()
    rows = conn.execute(
        sa.text("SELECT id, invoice_design FROM system_settings")
    ).fetchall()
    for row in rows:
        raw_design = row[1]
        if isinstance(raw_design, str):
            try:
                design = json.loads(raw_design)
            except ValueError:
                design = {}
        elif isinstance(raw_design, dict):
            design = dict(raw_design)
        else:
            design = {}

        design["template_preset"] = "MINIMAL_PAPER"
        design["show_party_details"] = False
        design["show_account_balance"] = False
        design["show_signature_box"] = False
        design["show_notes"] = False
        design["show_footer_legend"] = False

        conn.execute(
            sa.text(
                "UPDATE system_settings SET invoice_design = :design WHERE id = :id"
            ).bindparams(sa.bindparam("design", type_=sa.JSON())),
            {"design": design, "id": row[0]},
        )


def downgrade() -> None:
    op.drop_column("sale_order_lines", "is_promo_line")
    op.drop_column("sale_order_lines", "description")
    op.execute("DELETE FROM sale_order_lines WHERE product_id IS NULL")
    op.alter_column(
        "sale_order_lines",
        "product_id",
        existing_type=sa.Uuid(),
        nullable=False,
    )

    op.drop_index("ix_categories_name", table_name="categories")
    op.create_index("ix_categories_name", "categories", ["name"], unique=True)
    op.drop_index("ix_categories_parent_id", table_name="categories")
    op.drop_constraint("fk_categories_parent_id", "categories", type_="foreignkey")
    op.drop_column("categories", "parent_id")
