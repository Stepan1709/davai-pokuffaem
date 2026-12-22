"""Follows (with requests to closed profiles) and who may see a recipe.

Revision ID: 0028
Revises: 0027
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | None = None
depends_on: str | None = None

LISTS_TRIGGER = (
    "CREATE CONSTRAINT TRIGGER recipe_lists_cache AFTER UPDATE OF {columns} ON recipe"
    " DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION bump_lists()"
)


def upgrade() -> None:
    op.create_table(
        "follow",
        sa.Column(
            "follower_id",
            sa.Integer(),
            sa.ForeignKey("user.id", ondelete="CASCADE", name=op.f("fk_follow_follower_id_user")),
            primary_key=True,
        ),
        sa.Column(
            "followee_id",
            sa.Integer(),
            sa.ForeignKey("user.id", ondelete="CASCADE", name=op.f("fk_follow_followee_id_user")),
            primary_key=True,
        ),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("follower_id <> followee_id", name=op.f("ck_follow_not_self")),
        sa.CheckConstraint("status IN ('active', 'pending')", name=op.f("ck_follow_status")),
        sa.PrimaryKeyConstraint("follower_id", "followee_id", name=op.f("pk_follow")),
    )
    op.create_index("ix_follow_followee_id_status", "follow", ["followee_id", "status"])
    op.add_column(
        "recipe",
        sa.Column("visibility", sa.String(16), server_default="public", nullable=False),
    )
    op.create_check_constraint(
        "visibility", "recipe", "visibility IN ('public', 'followers', 'hidden')"
    )
    # Lists change when a recipe is shown to fewer people.
    op.execute("DROP TRIGGER recipe_lists_cache ON recipe")
    op.execute(LISTS_TRIGGER.format(columns="hidden, slug, published_revision_id, visibility"))


def downgrade() -> None:
    op.execute("DROP TRIGGER recipe_lists_cache ON recipe")
    op.execute(LISTS_TRIGGER.format(columns="hidden, slug, published_revision_id"))
    op.drop_constraint("visibility", "recipe", type_="check")
    op.drop_column("recipe", "visibility")
    op.drop_index("ix_follow_followee_id_status", table_name="follow")
    op.drop_table("follow")
