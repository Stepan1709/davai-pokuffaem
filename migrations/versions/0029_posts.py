"""Posts with photos and an attached recipe; reports on posts and on profiles.

Revision ID: 0029
Revises: 0028
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | None = None
depends_on: str | None = None


def _user(column: str, table: str, ondelete: str = "CASCADE") -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(
        column,
        sa.Integer(),
        sa.ForeignKey("user.id", ondelete=ondelete, name=op.f(f"fk_{table}_{column}_user")),
    )


def upgrade() -> None:
    op.create_table(
        "post",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "author_id",
            sa.Integer(),
            sa.ForeignKey("user.id", ondelete="CASCADE", name=op.f("fk_post_author_id_user")),
            nullable=False,
        ),
        sa.Column("text", sa.String(3000), nullable=False),
        sa.Column(
            "recipe_id",
            sa.Integer(),
            sa.ForeignKey("recipe.id", ondelete="SET NULL", name=op.f("fk_post_recipe_id_recipe")),
        ),
        sa.Column("comments_enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("hidden", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("edited_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_post")),
    )
    op.create_index("ix_post_author_id_id", "post", ["author_id", "id"])
    op.create_index("ix_post_recipe_id", "post", ["recipe_id"])
    op.create_table(
        "post_photo",
        sa.Column(
            "post_id",
            sa.Integer(),
            sa.ForeignKey("post.id", ondelete="CASCADE", name=op.f("fk_post_photo_post_id_post")),
            nullable=False,
        ),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("key", sa.String(32), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("post_id", "position", name=op.f("pk_post_photo")),
    )
    op.add_column(
        "notification",
        sa.Column(
            "post_id",
            sa.Integer(),
            sa.ForeignKey("post.id", ondelete="CASCADE", name=op.f("fk_notification_post_id_post")),
        ),
    )
    # A profile hidden after reports shows only its nickname until a moderator decides.
    op.add_column(
        "user", sa.Column("hidden", sa.Boolean(), server_default=sa.false(), nullable=False)
    )
    # A report is about exactly one thing.
    op.alter_column("report", "recipe_id", nullable=True)
    op.add_column(
        "report",
        sa.Column(
            "post_id",
            sa.Integer(),
            sa.ForeignKey("post.id", ondelete="CASCADE", name=op.f("fk_report_post_id_post")),
        ),
    )
    op.add_column("report", _user("profile_id", "report"))
    op.create_index("ix_report_post_id", "report", ["post_id"])
    op.create_index("ix_report_profile_id", "report", ["profile_id"])
    op.create_unique_constraint(op.f("uq_report_post_id_user_id"), "report", ["post_id", "user_id"])
    op.create_unique_constraint(
        op.f("uq_report_profile_id_user_id"), "report", ["profile_id", "user_id"]
    )
    op.create_check_constraint(
        "one_target", "report", "num_nonnulls(recipe_id, post_id, profile_id) = 1"
    )


def downgrade() -> None:
    op.execute("DELETE FROM report WHERE recipe_id IS NULL")
    op.drop_constraint("one_target", "report", type_="check")
    op.drop_constraint(op.f("uq_report_profile_id_user_id"), "report", type_="unique")
    op.drop_constraint(op.f("uq_report_post_id_user_id"), "report", type_="unique")
    op.drop_index("ix_report_profile_id", table_name="report")
    op.drop_index("ix_report_post_id", table_name="report")
    op.drop_column("report", "profile_id")
    op.drop_column("report", "post_id")
    op.alter_column("report", "recipe_id", nullable=False)
    op.drop_column("user", "hidden")
    op.drop_column("notification", "post_id")
    op.drop_table("post_photo")
    op.drop_index("ix_post_recipe_id", table_name="post")
    op.drop_index("ix_post_author_id_id", table_name="post")
    op.drop_table("post")
