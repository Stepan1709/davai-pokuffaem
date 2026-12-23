"""Marks «Я приготовил» keep the time: the same dish counts once in twelve hours.

Revision ID: 0036
Revises: 0035
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column("cooked", sa.Column("cooked_at", sa.DateTime(timezone=True), nullable=True))
    # A day was all that was known: noon in Moscow.
    op.execute("UPDATE cooked SET cooked_at = (day + time '12:00') AT TIME ZONE 'Europe/Moscow'")
    op.alter_column("cooked", "cooked_at", nullable=False)
    op.drop_constraint(op.f("pk_cooked"), "cooked", type_="primary")
    op.drop_column("cooked", "day")
    op.create_primary_key(op.f("pk_cooked"), "cooked", ["user_id", "recipe_id", "cooked_at"])


def downgrade() -> None:
    op.add_column("cooked", sa.Column("day", sa.Date(), nullable=True))
    op.execute("UPDATE cooked SET day = (cooked_at AT TIME ZONE 'Europe/Moscow')::date")
    op.execute(
        "DELETE FROM cooked a USING cooked b WHERE a.user_id = b.user_id"
        " AND a.recipe_id = b.recipe_id AND a.day = b.day AND a.cooked_at > b.cooked_at"
    )
    op.alter_column("cooked", "day", nullable=False)
    op.drop_constraint(op.f("pk_cooked"), "cooked", type_="primary")
    op.drop_column("cooked", "cooked_at")
    op.create_primary_key(op.f("pk_cooked"), "cooked", ["user_id", "recipe_id", "day"])
