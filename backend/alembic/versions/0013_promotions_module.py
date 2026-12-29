"""Crear tabla promotions para el módulo de Promociones y Ofertas (#44).

Revision ID: 0013_promotions_module
Revises: 0012_order_margin_preview
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_promotions_module"
down_revision: str | None = "0012_order_margin_preview"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "promotions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=140), nullable=False),
        sa.Column("promotion_type", sa.String(length=40), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("product_id", sa.Uuid(), nullable=True),
        sa.Column("category_id", sa.Uuid(), nullable=True),
        sa.Column("promo_price", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("min_quantity", sa.Integer(), nullable=True),
        sa.Column("pack_price", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("pay_quantity", sa.Integer(), nullable=True),
        sa.Column("discount_percent", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("threshold_amount", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["product_id"],
            ["products.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_promotions_promotion_type", "promotions", ["promotion_type"])
    op.create_index("ix_promotions_product_id", "promotions", ["product_id"])
    op.create_index("ix_promotions_category_id", "promotions", ["category_id"])


def downgrade() -> None:
    op.drop_index("ix_promotions_category_id", table_name="promotions")
    op.drop_index("ix_promotions_product_id", table_name="promotions")
    op.drop_index("ix_promotions_promotion_type", table_name="promotions")
    op.drop_table("promotions")
