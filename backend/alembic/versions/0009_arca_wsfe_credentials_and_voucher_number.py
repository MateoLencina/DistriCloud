"""Agregar credenciales ARCA WSAA/WSFEv1 y numeración fiscal correlativa CAE (#24).

Revision ID: 0009_arca_wsfe_and_cae
Revises: 0008_optional_fiscal_module
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_arca_wsfe_and_cae"
down_revision: str | None = "0008_optional_fiscal_module"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("fiscal_profiles") as batch_op:
        batch_op.add_column(
            sa.Column(
                "arca_environment",
                sa.String(length=20),
                nullable=False,
                server_default="DISABLED",
            )
        )
        batch_op.add_column(sa.Column("certificate_pem", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("private_key_pem", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("wsaa_token", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("wsaa_sign", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("wsaa_expires_at", sa.DateTime(timezone=True), nullable=True)
        )

    with op.batch_alter_table("sale_orders") as batch_op:
        batch_op.add_column(sa.Column("fiscal_voucher_number", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("sale_orders") as batch_op:
        batch_op.drop_column("fiscal_voucher_number")

    with op.batch_alter_table("fiscal_profiles") as batch_op:
        batch_op.drop_column("wsaa_expires_at")
        batch_op.drop_column("wsaa_sign")
        batch_op.drop_column("wsaa_token")
        batch_op.drop_column("private_key_pem")
        batch_op.drop_column("certificate_pem")
        batch_op.drop_column("arca_environment")
