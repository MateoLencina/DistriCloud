"""Agregar columna details en cash_accounts y normalizar BANK_TRANSFER a BANK_ACCOUNT (#52).

Revision ID: 0016_dynamic_cash_accounts
Revises: 0015_accounts_credit_notes
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016_dynamic_cash_accounts"
down_revision: str | None = "0015_accounts_credit_notes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "cash_accounts",
        sa.Column("details", sa.String(length=200), nullable=True),
    )
    op.execute(
        "UPDATE cash_accounts SET account_type = 'BANK_ACCOUNT' "
        "WHERE account_type = 'BANK_TRANSFER'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE cash_accounts SET account_type = 'BANK_TRANSFER' "
        "WHERE account_type = 'BANK_ACCOUNT'"
    )
    op.drop_column("cash_accounts", "details")
