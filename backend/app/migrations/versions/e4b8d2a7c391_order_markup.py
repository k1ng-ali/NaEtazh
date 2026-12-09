"""order_markup: own markup of an order over purchase cost

Revision ID: e4b8d2a7c391
Revises: d3a7f9c2b584
"""

import sqlalchemy as sa
from alembic import op

revision = "e4b8d2a7c391"
down_revision = "d3a7f9c2b584"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("markup_percent", sa.Numeric(6, 2), nullable=True))


def downgrade() -> None:
    op.drop_column("orders", "markup_percent")
