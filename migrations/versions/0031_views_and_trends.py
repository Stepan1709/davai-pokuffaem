"""Views of recipes and posts, views by the hour, and how quickly something gains attention.

Revision ID: 0031
Revises: 0030
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    for table in ("recipe", "post"):
        op.add_column(
            table, sa.Column("view_count", sa.Integer(), server_default="0", nullable=False)
        )
        op.add_column(
            table, sa.Column("trend_score", sa.Float(), server_default="0", nullable=False)
        )
    # Hours of the last two days: the worker weighs them into the trend and drops older ones.
    op.create_table(
        "view_hour",
        sa.Column("target_type", sa.String(8), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("hour", sa.DateTime(timezone=True), nullable=False),
        sa.Column("views", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("target_type", "target_id", "hour", name=op.f("pk_view_hour")),
    )
    op.create_index("ix_view_hour_hour", "view_hour", ["hour"])
    op.create_index("ix_recipe_like_created_at", "recipe_like", ["created_at"])
    op.create_index("ix_post_like_created_at", "post_like", ["created_at"])
    op.create_index("ix_comment_created_at", "comment", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_comment_created_at", table_name="comment")
    op.drop_index("ix_post_like_created_at", table_name="post_like")
    op.drop_index("ix_recipe_like_created_at", table_name="recipe_like")
    op.drop_table("view_hour")
    for table in ("post", "recipe"):
        op.drop_column(table, "trend_score")
        op.drop_column(table, "view_count")
