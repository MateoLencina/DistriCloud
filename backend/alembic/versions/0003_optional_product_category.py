"""Hacer category_id opcional en products para permitir alta solo con nombre (#5).

Revision ID: 0003_optional_product_category
Revises: 0002_catalog_and_stock
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_optional_product_category"
down_revision: str | None = "0002_catalog_and_stock"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("products") as batch_op:
        batch_op.alter_column(
            "category_id",
            existing_type=sa.Uuid(as_uuid=True),
            nullable=True,
        )


def downgrade() -> None:
    with op.batch_alter_table("products") as batch_op:
        batch_op.alter_column(
            "category_id",
            existing_type=sa.Uuid(as_uuid=True),
            nullable=False,
        )
