"""The plan of a week: which dish on which day.

Revision ID: 0050
Revises: 0049
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0050"
down_revision: str | None = "0049"
branch_labels: str | None = None
depends_on: str | None = None


def _ref(column: str, target: str) -> sa.Column[int]:
    return sa.Column(
        column,
        sa.Integer(),
        sa.ForeignKey(
            f"{target}.id", ondelete="CASCADE", name=op.f(f"fk_plan_dish_{column}_{target}")
        ),
        nullable=False,
    )


def upgrade() -> None:
    op.create_table(
        "plan_dish",
        sa.Column("id", sa.Integer(), nullable=False),
        _ref("user_id", "user"),
        sa.Column("day", sa.Date(), nullable=False),
        _ref("recipe_id", "recipe"),
        sa.Column("servings", sa.SmallInteger(), nullable=False),
        sa.Column("listed", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_plan_dish")),
        sa.UniqueConstraint(
            "user_id", "day", "recipe_id", name=op.f("uq_plan_dish_user_id_day_recipe_id")
        ),
    )
    op.create_index(op.f("ix_plan_dish_recipe_id"), "plan_dish", ["recipe_id"])


def downgrade() -> None:
    op.drop_table("plan_dish")
