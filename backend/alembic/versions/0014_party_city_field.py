"""Agregar columna city a customers y suppliers (#46).

Revision ID: 0014_party_city_field
Revises: 0013_promotions_module
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014_party_city_field"
down_revision: str | None = "0013_promotions_module"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "customers",
        sa.Column("city", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "suppliers",
        sa.Column("city", sa.String(length=100), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("suppliers", "city")
    op.drop_column("customers", "city")
