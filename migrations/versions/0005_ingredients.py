"""Product directory with its starting units and allergen tags.

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | None = None
depends_on: str | None = None

UNITS = [
    ("g", "г", "mass", 1),
    ("kg", "кг", "mass", 1000),
    ("ml", "мл", "volume", 1),
    ("l", "л", "volume", 1000),
    ("tsp", "ч. л.", "volume", 5),
    ("tbsp", "ст. л.", "volume", 15),
    ("cup", "стакан", "volume", 250),
    ("piece", "шт.", "piece", None),
    ("clove", "зубчик", "piece", None),
    ("bunch", "пучок", "piece", None),
    ("pinch", "щепотка", "piece", None),
]
TAGS = [
    ("gluten", "глютен", "allergen"),
    ("milk", "молочный белок", "allergen"),
    ("lactose", "лактоза", "allergen"),
    ("eggs", "яйца", "allergen"),
    ("nuts", "орехи", "allergen"),
    ("peanut", "арахис", "allergen"),
    ("soy", "соя", "allergen"),
    ("fish", "рыба", "allergen"),
    ("crustaceans", "ракообразные", "allergen"),
    ("molluscs", "моллюски", "allergen"),
    ("celery", "сельдерей", "allergen"),
    ("mustard", "горчица", "allergen"),
    ("sesame", "кунжут", "allergen"),
    ("sulphites", "сульфиты", "allergen"),
    ("lupin", "люпин", "allergen"),
    ("meat", "мясо", "origin"),
    ("poultry", "птица", "origin"),
    ("honey", "мёд", "origin"),
    ("gelatin", "желатин", "origin"),
]


def upgrade() -> None:
    unit = op.create_table(
        "unit",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(16), nullable=False),
        sa.Column("name", sa.String(32), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("factor", sa.Numeric(9, 2)),
        sa.UniqueConstraint("code", name="uq_unit_code"),
    )
    tag = op.create_table(
        "tag",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(32), nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.UniqueConstraint("code", name="uq_tag_code"),
    )
    op.bulk_insert(
        unit, [dict(zip(("code", "name", "kind", "factor"), u, strict=True)) for u in UNITS]
    )
    op.bulk_insert(tag, [dict(zip(("code", "name", "kind"), t, strict=True)) for t in TAGS])

    op.create_table(
        "ingredient",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("name_normalized", sa.String(100), nullable=False),
        sa.Column("kcal", sa.Numeric(7, 2)),
        sa.Column("protein", sa.Numeric(7, 2)),
        sa.Column("fat", sa.Numeric(7, 2)),
        sa.Column("carbs", sa.Numeric(7, 2)),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("source_ref", sa.String(100)),
        sa.Column("density", sa.Numeric(5, 3)),
        sa.Column("parent_id", sa.Integer()),
        sa.Column("status", sa.String(16), server_default="pending", nullable=False),
        sa.Column("proposed_by", sa.Integer()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("name_normalized", name="uq_ingredient_name_normalized"),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["ingredient.id"],
            name="fk_ingredient_parent_id_ingredient",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["proposed_by"], ["user.id"], name="fk_ingredient_proposed_by_user", ondelete="SET NULL"
        ),
    )
    op.create_index("ix_ingredient_parent_id", "ingredient", ["parent_id"])
    op.create_index("ix_ingredient_proposed_by", "ingredient", ["proposed_by"])
    op.create_index(
        "uq_ingredient_source_source_ref",
        "ingredient",
        ["source", "source_ref"],
        unique=True,
        postgresql_where=sa.text("source_ref IS NOT NULL"),
    )

    def of_ingredient(table: str) -> sa.ForeignKeyConstraint:
        return sa.ForeignKeyConstraint(
            ["ingredient_id"],
            ["ingredient.id"],
            name=f"fk_{table}_ingredient_id_ingredient",
            ondelete="CASCADE",
        )

    op.create_table(
        "ingredient_synonym",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ingredient_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("name_normalized", sa.String(100), nullable=False),
        of_ingredient("ingredient_synonym"),
        sa.UniqueConstraint(
            "ingredient_id",
            "name_normalized",
            name="uq_ingredient_synonym_ingredient_id_name_normalized",
        ),
    )
    op.create_table(
        "ingredient_unit",
        sa.Column("ingredient_id", sa.Integer(), primary_key=True),
        sa.Column("unit_id", sa.Integer(), primary_key=True),
        sa.Column("grams", sa.Numeric(9, 2), nullable=False),
        of_ingredient("ingredient_unit"),
        sa.ForeignKeyConstraint(["unit_id"], ["unit.id"], name="fk_ingredient_unit_unit_id_unit"),
    )
    op.create_table(
        "ingredient_tag",
        sa.Column("ingredient_id", sa.Integer(), primary_key=True),
        sa.Column("tag_id", sa.Integer(), primary_key=True),
        of_ingredient("ingredient_tag"),
        sa.ForeignKeyConstraint(["tag_id"], ["tag.id"], name="fk_ingredient_tag_tag_id_tag"),
    )


def downgrade() -> None:
    for table in ("ingredient_tag", "ingredient_unit", "ingredient_synonym", "ingredient"):
        op.drop_table(table)
    op.drop_table("tag")
    op.drop_table("unit")
