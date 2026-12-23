"""Marks «Я приготовил»: who cooked which recipe on which day.

Revision ID: 0035
Revises: 0034
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "cooked",
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("user.id", ondelete="CASCADE", name=op.f("fk_cooked_user_id_user")),
            nullable=False,
        ),
        sa.Column(
            "recipe_id",
            sa.Integer(),
            sa.ForeignKey("recipe.id", ondelete="CASCADE", name=op.f("fk_cooked_recipe_id_recipe")),
            nullable=False,
        ),
        sa.Column("day", sa.Date(), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "recipe_id", "day", name=op.f("pk_cooked")),
    )
    op.create_index(op.f("ix_cooked_recipe_id"), "cooked", ["recipe_id"])


def downgrade() -> None:
    op.drop_table("cooked")
