"""Streaks of one person: weeks with cooking and days on the site.

Revision ID: 0041
Revises: 0040
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0041"
down_revision: str | None = "0040"
branch_labels: str | None = None
depends_on: str | None = None


def _person(table: str) -> sa.Column[int]:
    return sa.Column(
        "user_id",
        sa.Integer(),
        sa.ForeignKey("user.id", ondelete="CASCADE", name=op.f(f"fk_{table}_user_id_user")),
        nullable=False,
    )


def _count(name: str, start: str) -> sa.Column[int]:
    return sa.Column(name, sa.Integer(), server_default=start, nullable=False)


def upgrade() -> None:
    op.create_table(
        "cooking_streak",
        _person("cooking_streak"),
        _count("length", "0"),
        _count("best", "0"),
        sa.Column("counted_week", sa.Date(), nullable=False),
        sa.Column("frozen_week", sa.Date(), nullable=True),
        _count("told", "0"),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_cooking_streak")),
    )
    op.create_table(
        "visit_streak",
        _person("visit_streak"),
        _count("length", "1"),
        _count("best", "1"),
        sa.Column("last_day", sa.Date(), nullable=False),
        sa.Column("forgiven", sa.Date(), nullable=True),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_visit_streak")),
    )


def downgrade() -> None:
    op.drop_table("visit_streak")
    op.drop_table("cooking_streak")
