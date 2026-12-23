"""The shopping list.

Revision ID: 0037
Revises: 0036
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | None = None
depends_on: str | None = None


def _link(table: str, column: str, target: str, ondelete: str | None = None) -> sa.ForeignKey:
    return sa.ForeignKey(
        f"{target}.id", ondelete=ondelete, name=op.f(f"fk_{table}_{column}_{target}")
    )


def upgrade() -> None:
    op.create_table(
        "shopping_recipe",
        sa.Column(
            "user_id",
            sa.Integer(),
            _link("shopping_recipe", "user_id", "user", "CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "recipe_id",
            sa.Integer(),
            _link("shopping_recipe", "recipe_id", "recipe", "CASCADE"),
            nullable=False,
        ),
        sa.Column("servings", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("user_id", "recipe_id", name=op.f("pk_shopping_recipe")),
    )
    op.create_index(op.f("ix_shopping_recipe_recipe_id"), "shopping_recipe", ["recipe_id"])
    op.create_table(
        "shopping_line",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "user_id",
            sa.Integer(),
            _link("shopping_line", "user_id", "user", "CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "recipe_id",
            sa.Integer(),
            _link("shopping_line", "recipe_id", "recipe", "SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "ingredient_id",
            sa.Integer(),
            _link("shopping_line", "ingredient_id", "ingredient", "SET NULL"),
            nullable=True,
        ),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("quantity", sa.Numeric(14, 3), nullable=True),
        sa.Column(
            "unit_id", sa.Integer(), _link("shopping_line", "unit_id", "unit"), nullable=True
        ),
        sa.Column("grams", sa.Numeric(14, 2), nullable=True),
        sa.Column("bought", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shopping_line")),
    )
    for column in ("user_id", "recipe_id", "ingredient_id"):
        op.create_index(op.f(f"ix_shopping_line_{column}"), "shopping_line", [column])


def downgrade() -> None:
    op.drop_table("shopping_line")
    op.drop_table("shopping_recipe")
