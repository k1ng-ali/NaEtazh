"""partner_details: full description and specs from the partner product page

Revision ID: d3a7f9c2b584
Revises: c4d8f1a6e259
"""

import sqlalchemy as sa
from alembic import op

revision = "d3a7f9c2b584"
down_revision = "c4d8f1a6e259"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("products", sa.Column("description_html", sa.Text(), nullable=True))
    op.add_column(
        "supplier_offers", sa.Column("details_fetched_at", sa.TIMESTAMP(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("supplier_offers", "details_fetched_at")
    op.drop_column("products", "description_html")
