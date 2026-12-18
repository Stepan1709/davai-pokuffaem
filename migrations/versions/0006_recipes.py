"""Recipes with revisions, ingredient lines and steps.

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "recipe",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slug", sa.String(64)),
        sa.Column("author_id", sa.Integer(), nullable=False),
        sa.Column("single_version", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("hidden", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("published_revision_id", sa.Integer()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("slug", name="uq_recipe_slug"),
        sa.ForeignKeyConstraint(
            ["author_id"], ["user.id"], name="fk_recipe_author_id_user", ondelete="CASCADE"
        ),
    )
    op.create_index("ix_recipe_author_id", "recipe", ["author_id"])
    op.create_table(
        "recipe_revision",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("recipe_id", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("title", sa.String(100), server_default="", nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("cuisine", sa.String(24)),
        sa.Column("dish_type", sa.String(16)),
        sa.Column("difficulty", sa.String(8)),
        sa.Column("servings", sa.Integer(), server_default="4", nullable=False),
        sa.Column("active_minutes", sa.Integer()),
        sa.Column("total_minutes", sa.Integer()),
        sa.Column("finished_weight", sa.Numeric(9, 2)),
        sa.Column("kcal_total", sa.Numeric(10, 2), server_default="0", nullable=False),
        sa.Column("protein_total", sa.Numeric(10, 2), server_default="0", nullable=False),
        sa.Column("fat_total", sa.Numeric(10, 2), server_default="0", nullable=False),
        sa.Column("carbs_total", sa.Numeric(10, 2), server_default="0", nullable=False),
        sa.Column("weight_g", sa.Numeric(10, 2)),
        sa.Column("nutrition_missing", sa.JSON(), server_default=sa.text("'[]'"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("recipe_id", "number", name="uq_recipe_revision_recipe_id_number"),
        sa.ForeignKeyConstraint(
            ["recipe_id"],
            ["recipe.id"],
            name="fk_recipe_revision_recipe_id_recipe",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_recipe_revision_recipe_id", "recipe_revision", ["recipe_id"])
    op.create_index(
        "uq_recipe_revision_one_draft",
        "recipe_revision",
        ["recipe_id"],
        unique=True,
        postgresql_where=sa.text("status = 'draft'"),
    )
    op.create_foreign_key(
        "fk_recipe_published_revision_id_recipe_revision",
        "recipe",
        "recipe_revision",
        ["published_revision_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_table(
        "recipe_ingredient",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("revision_id", sa.Integer(), nullable=False),
        sa.Column("line_key", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("group_name", sa.String(50), server_default="", nullable=False),
        sa.Column("ingredient_id", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.Numeric(10, 3)),
        sa.Column("unit_id", sa.Integer()),
        sa.Column("grams", sa.Numeric(10, 2)),
        sa.Column("optional", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.ForeignKeyConstraint(
            ["revision_id"],
            ["recipe_revision.id"],
            name="fk_recipe_ingredient_revision_id_recipe_revision",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["ingredient_id"],
            ["ingredient.id"],
            name="fk_recipe_ingredient_ingredient_id_ingredient",
        ),
        sa.ForeignKeyConstraint(["unit_id"], ["unit.id"], name="fk_recipe_ingredient_unit_id_unit"),
    )
    op.create_index("ix_recipe_ingredient_revision_id", "recipe_ingredient", ["revision_id"])
    op.create_index("ix_recipe_ingredient_ingredient_id", "recipe_ingredient", ["ingredient_id"])
    op.create_table(
        "recipe_step",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("revision_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("timer_seconds", sa.Integer()),
        sa.ForeignKeyConstraint(
            ["revision_id"],
            ["recipe_revision.id"],
            name="fk_recipe_step_revision_id_recipe_revision",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_recipe_step_revision_id", "recipe_step", ["revision_id"])


def downgrade() -> None:
    op.drop_table("recipe_step")
    op.drop_table("recipe_ingredient")
    op.drop_constraint(
        "fk_recipe_published_revision_id_recipe_revision", "recipe", type_="foreignkey"
    )
    op.drop_table("recipe_revision")
    op.drop_table("recipe")
