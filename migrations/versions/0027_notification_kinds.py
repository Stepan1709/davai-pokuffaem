"""Notifications say what happened and who did it: a like, a comment, a follower.

Revision ID: 0027
Revises: 0026
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "notification",
        sa.Column("kind", sa.String(32), server_default="system", nullable=False),
    )
    op.add_column(
        "notification",
        sa.Column(
            "actor_id",
            sa.Integer(),
            sa.ForeignKey(
                "user.id", ondelete="CASCADE", name=op.f("fk_notification_actor_id_user")
            ),
        ),
    )
    op.add_column(
        "notification",
        sa.Column(
            "recipe_id",
            sa.Integer(),
            sa.ForeignKey(
                "recipe.id", ondelete="CASCADE", name=op.f("fk_notification_recipe_id_recipe")
            ),
        ),
    )
    # The bell reads the newest notices of one person; this index serves the old one's queries too.
    op.create_index("ix_notification_user_id_id", "notification", ["user_id", "id"])
    op.drop_index("ix_notification_user_id", table_name="notification")


def downgrade() -> None:
    op.create_index("ix_notification_user_id", "notification", ["user_id"])
    op.drop_index("ix_notification_user_id_id", table_name="notification")
    for column in ("recipe_id", "actor_id", "kind"):
        op.drop_column("notification", column)
