"""Views of an author's recipes and posts by the day, for their statistics.

Revision ID: 0033
Revises: 0032
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "author_day",
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("user.id", ondelete="CASCADE", name=op.f("fk_author_day_user_id_user")),
            nullable=False,
        ),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("views", sa.Integer(), server_default="0", nullable=False),
        sa.PrimaryKeyConstraint("user_id", "day", name=op.f("pk_author_day")),
    )
    op.create_index("ix_follow_followee_id_created_at", "follow", ["followee_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_follow_followee_id_created_at", table_name="follow")
    op.drop_table("author_day")
