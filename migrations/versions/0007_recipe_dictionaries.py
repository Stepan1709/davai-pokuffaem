"""Cuisines and dish types as tables; recipes outlive their author.

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | None = None
depends_on: str | None = None

CUISINES = {
    "russian": "русская",
    "italian": "итальянская",
    "french": "французская",
    "georgian": "грузинская",
    "japanese": "японская",
    "chinese": "китайская",
    "korean": "корейская",
    "thai": "тайская",
    "indian": "индийская",
    "mexican": "мексиканская",
    "american": "американская",
    "mediterranean": "средиземноморская",
    "german": "немецкая",
    "turkish": "турецкая",
    "uzbek": "узбекская",
    "other": "другая",
}
DISH_TYPES = {
    "breakfast": "завтрак",
    "lunch": "обед",
    "dinner": "ужин",
    "snack": "перекус",
    "dessert": "десерт",
    "drink": "напиток",
}


def _dictionary(table: str, rows: dict[str, str]) -> None:
    created = op.create_table(
        table,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(40), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.UniqueConstraint("code", name=f"uq_{table}_code"),
    )
    op.bulk_insert(
        created,
        [
            {"code": code, "name": name, "position": position}
            for position, (code, name) in enumerate(rows.items(), start=1)
        ],
    )


def _link(table: str, old: str, new: str) -> None:
    op.add_column("recipe_revision", sa.Column(new, sa.Integer()))
    op.create_foreign_key(
        f"fk_recipe_revision_{new}_{table}",
        "recipe_revision",
        table,
        [new],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(f"ix_recipe_revision_{new}", "recipe_revision", [new])
    op.execute(
        f"UPDATE recipe_revision SET {new} = "  # noqa: S608
        f"(SELECT id FROM {table} WHERE code = recipe_revision.{old})"
    )
    op.drop_column("recipe_revision", old)


def upgrade() -> None:
    _dictionary("cuisine", CUISINES)
    _dictionary("dish_type", DISH_TYPES)
    _link("cuisine", "cuisine", "cuisine_id")
    _link("dish_type", "dish_type", "dish_type_id")
    op.drop_constraint("fk_recipe_author_id_user", "recipe", type_="foreignkey")
    op.alter_column("recipe", "author_id", nullable=True)
    op.create_foreign_key(
        "fk_recipe_author_id_user", "recipe", "user", ["author_id"], ["id"], ondelete="SET NULL"
    )


def _unlink(table: str, old: str, new: str, size: int) -> None:
    op.add_column("recipe_revision", sa.Column(old, sa.String(size)))
    op.execute(
        f"UPDATE recipe_revision SET {old} = "  # noqa: S608
        f"(SELECT code FROM {table} WHERE id = recipe_revision.{new})"
    )
    op.drop_index(f"ix_recipe_revision_{new}", "recipe_revision")
    op.drop_constraint(f"fk_recipe_revision_{new}_{table}", "recipe_revision", type_="foreignkey")
    op.drop_column("recipe_revision", new)


def downgrade() -> None:
    op.execute("DELETE FROM recipe WHERE author_id IS NULL")
    op.drop_constraint("fk_recipe_author_id_user", "recipe", type_="foreignkey")
    op.alter_column("recipe", "author_id", nullable=False)
    op.create_foreign_key(
        "fk_recipe_author_id_user", "recipe", "user", ["author_id"], ["id"], ondelete="CASCADE"
    )
    _unlink("cuisine", "cuisine", "cuisine_id", 24)
    _unlink("dish_type", "dish_type", "dish_type_id", 16)
    op.drop_table("dish_type")
    op.drop_table("cuisine")
