"""A shopping list may belong to a board instead of a person.

Revision ID: 0045
Revises: 0044
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0045"
down_revision: str | None = "0044"
branch_labels: str | None = None
depends_on: str | None = None

TABLES = ("shopping_recipe", "shopping_line")


def upgrade() -> None:
    # The pair of a person and a recipe was the key; a board has no person.
    op.drop_constraint(op.f("pk_shopping_recipe"), "shopping_recipe", type_="primary")
    op.execute("ALTER TABLE shopping_recipe ADD COLUMN id serial")
    op.create_primary_key(op.f("pk_shopping_recipe"), "shopping_recipe", ["id"])
    for table in TABLES:
        op.alter_column(table, "user_id", existing_type=sa.Integer(), nullable=True)
        op.add_column(
            table,
            sa.Column(
                "board_id",
                sa.Integer(),
                sa.ForeignKey(
                    "board.id", ondelete="CASCADE", name=op.f(f"fk_{table}_board_id_board")
                ),
                nullable=True,
            ),
        )
        op.create_check_constraint(
            op.f(f"ck_{table}_one_owner"), table, "num_nonnulls(user_id, board_id) = 1"
        )
    op.create_index(op.f("ix_shopping_line_board_id"), "shopping_line", ["board_id"])
    for column in ("user_id", "board_id"):
        op.create_unique_constraint(
            op.f(f"uq_shopping_recipe_{column}_recipe_id"),
            "shopping_recipe",
            [column, "recipe_id"],
        )


def downgrade() -> None:
    for table in TABLES:
        op.execute(sa.text(f"DELETE FROM {table} WHERE board_id IS NOT NULL"))  # noqa: S608
    for column in ("user_id", "board_id"):
        op.drop_constraint(op.f(f"uq_shopping_recipe_{column}_recipe_id"), "shopping_recipe")
    op.drop_index(op.f("ix_shopping_line_board_id"), "shopping_line")
    for table in TABLES:
        op.drop_constraint(op.f(f"ck_{table}_one_owner"), table)
        op.drop_column(table, "board_id")
        op.alter_column(table, "user_id", existing_type=sa.Integer(), nullable=False)
    op.drop_constraint(op.f("pk_shopping_recipe"), "shopping_recipe", type_="primary")
    op.drop_column("shopping_recipe", "id")
    op.create_primary_key(op.f("pk_shopping_recipe"), "shopping_recipe", ["user_id", "recipe_id"])
