"""Photos that go with «Я приготовил», their likes, notices and complaints.

Revision ID: 0046
Revises: 0045
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0046"
down_revision: str | None = "0045"
branch_labels: str | None = None
depends_on: str | None = None


def _ref(table: str, column: str, target: str, *, nullable: bool = False) -> sa.Column[int]:
    name = op.f(f"fk_{table}_{column}_{target}")
    return sa.Column(
        column,
        sa.Integer(),
        sa.ForeignKey(f"{target}.id", ondelete="CASCADE", name=name),
        nullable=nullable,
    )


def _time() -> sa.Column[object]:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    )


_COUNT_LIKE = """
CREATE OR REPLACE FUNCTION count_like() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    step integer := CASE WHEN TG_OP = 'INSERT' THEN 1 ELSE -1 END;
    row_ record := CASE WHEN TG_OP = 'INSERT' THEN NEW ELSE OLD END;
BEGIN
    IF TG_TABLE_NAME = 'recipe_like' THEN
        UPDATE recipe SET like_count = like_count + step WHERE id = row_.recipe_id;
    ELSIF TG_TABLE_NAME = 'post_like' THEN
        UPDATE post SET like_count = like_count + step WHERE id = row_.post_id;{snap}
    ELSE
        UPDATE comment SET like_count = like_count + step WHERE id = row_.comment_id;
    END IF;
    RETURN NULL;
END $$;
"""
_SNAP = """
    ELSIF TG_TABLE_NAME = 'snap_like' THEN
        UPDATE snap SET like_count = like_count + step WHERE id = row_.snap_id;"""


def _one_target(columns: str) -> None:
    op.drop_constraint(op.f("ck_report_one_target"), "report", type_="check")
    op.create_check_constraint(
        op.f("ck_report_one_target"), "report", f"num_nonnulls({columns}) = 1"
    )


def upgrade() -> None:
    op.create_table(
        "snap",
        sa.Column("id", sa.Integer(), nullable=False),
        _ref("snap", "author_id", "user"),
        _ref("snap", "recipe_id", "recipe"),
        sa.Column("photo_key", sa.String(32), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("text", sa.String(300), server_default="", nullable=False),
        sa.Column("hidden", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("like_count", sa.Integer(), server_default="0", nullable=False),
        _time(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_snap")),
    )
    op.create_index(op.f("ix_snap_author_id"), "snap", ["author_id"])
    op.create_index("ix_snap_recipe_id_created_at", "snap", ["recipe_id", "created_at"])
    op.create_table(
        "snap_like",
        _ref("snap_like", "user_id", "user"),
        _ref("snap_like", "snap_id", "snap"),
        _time(),
        sa.PrimaryKeyConstraint("user_id", "snap_id", name=op.f("pk_snap_like")),
    )
    op.create_index(op.f("ix_snap_like_snap_id"), "snap_like", ["snap_id"])
    op.execute(_COUNT_LIKE.format(snap=_SNAP))
    op.execute(
        "CREATE TRIGGER snap_like_count AFTER INSERT OR DELETE ON snap_like"
        " FOR EACH ROW EXECUTE FUNCTION count_like()"
    )
    op.add_column("notification", _ref("notification", "snap_id", "snap", nullable=True))
    op.add_column("report", _ref("report", "snap_id", "snap", nullable=True))
    op.create_index(op.f("ix_report_snap_id"), "report", ["snap_id"])
    op.create_unique_constraint(op.f("uq_report_snap_id_user_id"), "report", ["snap_id", "user_id"])
    _one_target("recipe_id, post_id, profile_id, comment_id, snap_id")


def downgrade() -> None:
    op.execute("DELETE FROM report WHERE snap_id IS NOT NULL")
    _one_target("recipe_id, post_id, profile_id, comment_id")
    op.drop_constraint(op.f("uq_report_snap_id_user_id"), "report", type_="unique")
    op.drop_index(op.f("ix_report_snap_id"), "report")
    op.drop_column("report", "snap_id")
    op.drop_column("notification", "snap_id")
    op.drop_table("snap_like")
    op.execute(_COUNT_LIKE.format(snap=""))
    op.drop_table("snap")
