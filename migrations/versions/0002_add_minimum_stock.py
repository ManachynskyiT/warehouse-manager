"""add minimum_stock to products

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("products") as batch:
        batch.add_column(
            sa.Column("minimum_stock", sa.Integer(), nullable=False, server_default="5")
        )
        batch.create_check_constraint(
            "ck_products_minimum_stock_non_negative", "minimum_stock >= 0"
        )


def downgrade() -> None:
    with op.batch_alter_table("products") as batch:
        batch.drop_constraint("ck_products_minimum_stock_non_negative", type_="check")
        batch.drop_column("minimum_stock")
