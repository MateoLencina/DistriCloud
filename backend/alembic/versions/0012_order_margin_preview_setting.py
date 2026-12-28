"""Agregar columna show_order_margin_preview a system_settings (#42).

Revision ID: 0012_order_margin_preview
Revises: 0011_invoice_design_settings
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_order_margin_preview"
down_revision: str | None = "0011_invoice_design_settings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "system_settings",
        sa.Column(
            "show_order_margin_preview",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )


def downgrade() -> None:
    op.drop_column("system_settings", "show_order_margin_preview")
