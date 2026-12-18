"""Search table of published recipes.

Revision ID: 0013
Revises: 0012
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "recipe_search",
        sa.Column("recipe_id", sa.Integer(), primary_key=True),
        sa.Column("revision_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(100), nullable=False),
        sa.Column("document", postgresql.TSVECTOR(), nullable=False),
        sa.Column("cuisine_id", sa.Integer()),
        sa.Column("dish_type_id", sa.Integer()),
        sa.Column("difficulty", sa.String(8)),
        sa.Column("total_minutes", sa.Integer()),
        sa.Column("kcal", sa.Numeric(10, 2), nullable=False),
        sa.Column("protein", sa.Numeric(10, 2), nullable=False),
        sa.Column("fat", sa.Numeric(10, 2), nullable=False),
        sa.Column("carbs", sa.Numeric(10, 2), nullable=False),
        sa.Column("line_count", sa.Integer(), nullable=False),
        sa.Column("tags", postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column("ingredient_ids", postgresql.ARRAY(sa.Integer()), nullable=False),
        sa.Column("variant_kinds", postgresql.ARRAY(sa.String()), nullable=False),
        sa.ForeignKeyConstraint(
            ["recipe_id"],
            ["recipe.id"],
            name="fk_recipe_search_recipe_id_recipe",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_recipe_search_document", "recipe_search", ["document"], postgresql_using="gin"
    )
    op.create_index("ix_recipe_search_tags", "recipe_search", ["tags"], postgresql_using="gin")
    op.create_index(
        "ix_recipe_search_ingredient_ids",
        "recipe_search",
        ["ingredient_ids"],
        postgresql_using="gin",
    )
    op.create_index(
        "ix_recipe_search_total_minutes", "recipe_search", ["total_minutes", "recipe_id"]
    )
    op.create_table("search_lexeme", sa.Column("lexeme", sa.String(64), primary_key=True))


def downgrade() -> None:
    op.drop_table("search_lexeme")
    op.drop_table("recipe_search")
