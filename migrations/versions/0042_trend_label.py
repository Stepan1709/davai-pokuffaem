"""What a recipe or a post is popular over: the hour, the day or the week.

Revision ID: 0042
Revises: 0041
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0042"
down_revision: str | None = "0041"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    for table in ("recipe", "post"):
        op.add_column(table, sa.Column("trend_label", sa.String(4), nullable=True))


def downgrade() -> None:
    for table in ("recipe", "post"):
        op.drop_column(table, "trend_label")
