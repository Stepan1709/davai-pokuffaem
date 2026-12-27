"""Shared boards of recipes.

Revision ID: 0044
Revises: 0043
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0044"
down_revision: str | None = "0043"
branch_labels: str | None = None
depends_on: str | None = None


def _ref(table: str, column: str, target: str, ondelete: str = "CASCADE") -> sa.Column[int]:
    name = op.f(f"fk_{table}_{column}_{target}")
    return sa.Column(
        column,
        sa.Integer(),
        sa.ForeignKey(f"{target}.id", ondelete=ondelete, name=name),
        nullable=ondelete != "CASCADE",
    )


def _time(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "board",
        sa.Column("id", sa.Integer(), nullable=False),
        _ref("board", "owner_id", "user"),
        sa.Column("title", sa.String(60), nullable=False),
        sa.Column("open", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("token", sa.String(32), nullable=True),
        _time("created_at"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_board")),
        sa.UniqueConstraint("token", name=op.f("uq_board_token")),
    )
    op.create_index(op.f("ix_board_owner_id"), "board", ["owner_id"])
    op.create_table(
        "board_member",
        _ref("board_member", "board_id", "board"),
        _ref("board_member", "user_id", "user"),
        sa.Column("status", sa.String(16), nullable=False),
        _time("since"),
        sa.PrimaryKeyConstraint("board_id", "user_id", name=op.f("pk_board_member")),
        sa.CheckConstraint(
            "status IN ('invited', 'active', 'declined')", name=op.f("ck_board_member_status")
        ),
    )
    op.create_index(op.f("ix_board_member_user_id"), "board_member", ["user_id"])
    op.create_table(
        "board_recipe",
        sa.Column("id", sa.Integer(), nullable=False),
        _ref("board_recipe", "board_id", "board"),
        _ref("board_recipe", "recipe_id", "recipe"),
        _ref("board_recipe", "added_by", "user", "SET NULL"),
        _time("added_at"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_board_recipe")),
        sa.UniqueConstraint(
            "board_id", "recipe_id", name=op.f("uq_board_recipe_board_id_recipe_id")
        ),
    )
    for column in ("recipe_id", "added_by"):
        op.create_index(op.f(f"ix_board_recipe_{column}"), "board_recipe", [column])
    op.create_table(
        "board_vote",
        _ref("board_vote", "item_id", "board_recipe"),
        _ref("board_vote", "user_id", "user"),
        sa.PrimaryKeyConstraint("item_id", "user_id", name=op.f("pk_board_vote")),
    )
    op.create_index(op.f("ix_board_vote_user_id"), "board_vote", ["user_id"])


def downgrade() -> None:
    for table in ("board_vote", "board_recipe", "board_member", "board"):
        op.drop_table(table)
