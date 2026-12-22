"""Likes of recipes, posts and comments; comments with one level of replies.

The database keeps the counters itself, so a cascade (an account deleted, a comment with
its replies) cannot leave them wrong.

Revision ID: 0030
Revises: 0029
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | None = None
depends_on: str | None = None

COUNT = sa.Integer()


def _fk(column: str, table: str, target: str, nullable: bool = False) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(
        column,
        sa.Integer(),
        sa.ForeignKey(
            f"{target}.id", ondelete="CASCADE", name=op.f(f"fk_{table}_{column}_{target}")
        ),
        nullable=nullable,
    )


def _like_table(name: str, target: str) -> None:
    op.create_table(
        name,
        _fk("user_id", name, "user"),
        _fk(f"{target}_id", name, target),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("user_id", f"{target}_id", name=op.f(f"pk_{name}")),
    )
    op.create_index(f"ix_{name}_{target}_id", name, [f"{target}_id"])


def _counter(table: str) -> None:
    op.add_column(table, sa.Column("like_count", COUNT, server_default="0", nullable=False))


LIKES = """
CREATE FUNCTION count_like() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    step integer := CASE WHEN TG_OP = 'INSERT' THEN 1 ELSE -1 END;
    row_ record := CASE WHEN TG_OP = 'INSERT' THEN NEW ELSE OLD END;
BEGIN
    IF TG_TABLE_NAME = 'recipe_like' THEN
        UPDATE recipe SET like_count = like_count + step WHERE id = row_.recipe_id;
    ELSIF TG_TABLE_NAME = 'post_like' THEN
        UPDATE post SET like_count = like_count + step WHERE id = row_.post_id;
    ELSE
        UPDATE comment SET like_count = like_count + step WHERE id = row_.comment_id;
    END IF;
    RETURN NULL;
END $$;
"""

# Only comments that are shown count; hiding one after reports takes it off.
COMMENTS = """
CREATE FUNCTION count_comment() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    step integer;
    row_ record;
BEGIN
    IF TG_OP = 'INSERT' THEN
        row_ := NEW;
        step := CASE WHEN NEW.hidden THEN 0 ELSE 1 END;
    ELSIF TG_OP = 'DELETE' THEN
        row_ := OLD;
        step := CASE WHEN OLD.hidden THEN 0 ELSE -1 END;
    ELSE
        row_ := NEW;
        step := (CASE WHEN NEW.hidden THEN 0 ELSE 1 END) - (CASE WHEN OLD.hidden THEN 0 ELSE 1 END);
    END IF;
    IF step <> 0 THEN
        UPDATE recipe SET comment_count = comment_count + step WHERE id = row_.recipe_id;
        UPDATE post SET comment_count = comment_count + step WHERE id = row_.post_id;
    END IF;
    RETURN NULL;
END $$;
"""


def upgrade() -> None:
    op.add_column(
        "recipe",
        sa.Column("comments_enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    for table in ("recipe", "post"):
        _counter(table)
        op.add_column(table, sa.Column("comment_count", COUNT, server_default="0", nullable=False))
    op.create_table(
        "comment",
        sa.Column("id", sa.Integer(), primary_key=True),
        _fk("author_id", "comment", "user"),
        _fk("recipe_id", "comment", "recipe", nullable=True),
        _fk("post_id", "comment", "post", nullable=True),
        sa.Column(
            "parent_id",
            sa.Integer(),
            sa.ForeignKey(
                "comment.id", ondelete="CASCADE", name=op.f("fk_comment_parent_id_comment")
            ),
        ),
        sa.Column("text", sa.String(1000), nullable=False),
        sa.Column("hidden", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("like_count", COUNT, server_default="0", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_comment")),
        sa.CheckConstraint(
            "num_nonnulls(recipe_id, post_id) = 1", name=op.f("ck_comment_one_target")
        ),
    )
    op.create_index("ix_comment_recipe_id_id", "comment", ["recipe_id", "id"])
    op.create_index("ix_comment_post_id_id", "comment", ["post_id", "id"])
    op.create_index("ix_comment_parent_id", "comment", ["parent_id"])
    op.create_index("ix_comment_author_id", "comment", ["author_id"])
    _like_table("recipe_like", "recipe")
    _like_table("post_like", "post")
    _like_table("comment_like", "comment")
    op.execute(LIKES)
    op.execute(COMMENTS)
    for table in ("recipe_like", "post_like", "comment_like"):
        op.execute(
            f"CREATE TRIGGER {table}_count AFTER INSERT OR DELETE ON {table}"
            " FOR EACH ROW EXECUTE FUNCTION count_like()"
        )
    op.execute(
        "CREATE TRIGGER comment_count AFTER INSERT OR DELETE OR UPDATE OF hidden ON comment"
        " FOR EACH ROW EXECUTE FUNCTION count_comment()"
    )
    op.add_column("notification", _fk("comment_id", "notification", "comment", nullable=True))
    op.add_column("report", _fk("comment_id", "report", "comment", nullable=True))
    op.create_index("ix_report_comment_id", "report", ["comment_id"])
    op.create_unique_constraint(
        op.f("uq_report_comment_id_user_id"), "report", ["comment_id", "user_id"]
    )
    op.drop_constraint("one_target", "report", type_="check")
    op.create_check_constraint(
        "one_target", "report", "num_nonnulls(recipe_id, post_id, profile_id, comment_id) = 1"
    )


def downgrade() -> None:
    op.execute("DELETE FROM report WHERE comment_id IS NOT NULL")
    op.drop_constraint("one_target", "report", type_="check")
    op.create_check_constraint(
        "one_target", "report", "num_nonnulls(recipe_id, post_id, profile_id) = 1"
    )
    op.drop_constraint(op.f("uq_report_comment_id_user_id"), "report", type_="unique")
    op.drop_index("ix_report_comment_id", table_name="report")
    op.drop_column("report", "comment_id")
    op.drop_column("notification", "comment_id")
    for table in ("comment_like", "post_like", "recipe_like"):
        op.drop_table(table)
    op.drop_table("comment")
    op.execute("DROP FUNCTION count_comment()")
    op.execute("DROP FUNCTION count_like()")
    for table in ("post", "recipe"):
        op.drop_column(table, "comment_count")
        op.drop_column(table, "like_count")
    op.drop_column("recipe", "comments_enabled")
