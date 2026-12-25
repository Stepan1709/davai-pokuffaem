"""Shared streaks and their badges.

Revision ID: 0040
Revises: 0039
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0040"
down_revision: str | None = "0039"
branch_labels: str | None = None
depends_on: str | None = None


def _person(table: str, column: str, ondelete: str = "CASCADE") -> sa.Column[int]:
    return sa.Column(
        column,
        sa.Integer(),
        sa.ForeignKey("user.id", ondelete=ondelete, name=op.f(f"fk_{table}_{column}_user")),
        nullable=ondelete != "CASCADE",
    )


def _time(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "streak",
        sa.Column("id", sa.Integer(), nullable=False),
        _person("streak", "first_id"),
        _person("streak", "second_id"),
        sa.Column("status", sa.String(8), server_default="invited", nullable=False),
        _time("created_at"),
        sa.Column("length", sa.Integer(), server_default="0", nullable=False),
        sa.Column("best", sa.Integer(), server_default="0", nullable=False),
        *(
            sa.Column(name, sa.Date(), nullable=True)
            for name in (
                "counted_week",
                "frozen_week",
                "first_reminded",
                "second_reminded",
                "first_cheered",
                "second_cheered",
            )
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_streak")),
        sa.CheckConstraint("first_id <> second_id", name=op.f("ck_streak_not_self")),
    )
    op.create_index(op.f("ix_streak_first_id"), "streak", ["first_id"])
    op.create_index(op.f("ix_streak_second_id"), "streak", ["second_id"])
    op.create_index(
        "uq_streak_pair",
        "streak",
        [sa.text("least(first_id, second_id)"), sa.text("greatest(first_id, second_id)")],
        unique=True,
        postgresql_where=sa.text("status <> 'ended'"),
    )
    op.create_table(
        "streak_badge",
        sa.Column("id", sa.Integer(), nullable=False),
        _person("streak_badge", "user_id"),
        _person("streak_badge", "partner_id", "SET NULL"),
        sa.Column("weeks", sa.Integer(), nullable=False),
        _time("reached_at"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_streak_badge")),
        sa.UniqueConstraint(
            "user_id", "partner_id", "weeks", name=op.f("uq_streak_badge_user_id_partner_id_weeks")
        ),
    )
    op.create_index(op.f("ix_streak_badge_partner_id"), "streak_badge", ["partner_id"])


def downgrade() -> None:
    op.drop_table("streak_badge")
    op.drop_table("streak")
