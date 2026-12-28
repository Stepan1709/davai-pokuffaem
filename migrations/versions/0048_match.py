"""What a person says of dishes they cooked and of their taste.

Revision ID: 0048
Revises: 0047
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0048"
down_revision: str | None = "0047"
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


def upgrade() -> None:
    op.create_table(
        "dish_opinion",
        _ref("dish_opinion", "user_id", "user"),
        _ref("dish_opinion", "recipe_id", "recipe"),
        sa.Column("liked", sa.SmallInteger(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("liked BETWEEN -1 AND 1", name=op.f("ck_dish_opinion_liked")),
        sa.PrimaryKeyConstraint("user_id", "recipe_id", name=op.f("pk_dish_opinion")),
    )
    op.create_index(op.f("ix_dish_opinion_recipe_id"), "dish_opinion", ["recipe_id"])
    op.create_table(
        "taste_choice",
        sa.Column("id", sa.Integer(), nullable=False),
        _ref("taste_choice", "user_id", "user"),
        _ref("taste_choice", "cuisine_id", "cuisine", nullable=True),
        _ref("taste_choice", "dish_type_id", "dish_type", nullable=True),
        _ref("taste_choice", "ingredient_id", "ingredient", nullable=True),
        sa.Column("likes", sa.Boolean(), nullable=False),
        sa.CheckConstraint(
            "num_nonnulls(cuisine_id, dish_type_id, ingredient_id) = 1",
            name=op.f("ck_taste_choice_one_target"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_taste_choice")),
        sa.UniqueConstraint(
            "user_id", "cuisine_id", name=op.f("uq_taste_choice_user_id_cuisine_id")
        ),
        sa.UniqueConstraint(
            "user_id", "dish_type_id", name=op.f("uq_taste_choice_user_id_dish_type_id")
        ),
        sa.UniqueConstraint(
            "user_id", "ingredient_id", name=op.f("uq_taste_choice_user_id_ingredient_id")
        ),
    )


def downgrade() -> None:
    op.drop_table("taste_choice")
    op.drop_table("dish_opinion")
