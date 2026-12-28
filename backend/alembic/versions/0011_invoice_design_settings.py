"""Agregar columna invoice_design (JSON) a system_settings (#40).

Revision ID: 0011_invoice_design_settings
Revises: 0010_system_settings_module
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_invoice_design_settings"
down_revision: str | None = "0010_system_settings_module"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "system_settings",
        sa.Column("invoice_design", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("system_settings", "invoice_design")
