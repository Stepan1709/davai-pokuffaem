"""Safe alternatives of a product: soy milk for milk.

Revision ID: 0023
Revises: 0022
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "ingredient_alternative",
        sa.Column("ingredient_id", sa.Integer(), nullable=False),
        sa.Column("alternative_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "ingredient_id <> alternative_id", name="ck_ingredient_alternative_not_itself"
        ),
        sa.ForeignKeyConstraint(
            ["ingredient_id"],
            ["ingredient.id"],
            name="fk_ingredient_alternative_ingredient_id_ingredient",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["alternative_id"],
            ["ingredient.id"],
            name="fk_ingredient_alternative_alternative_id_ingredient",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "ingredient_id", "alternative_id", name="pk_ingredient_alternative"
        ),
    )
    op.create_index(
        "ix_ingredient_alternative_alternative_id", "ingredient_alternative", ["alternative_id"]
    )


def downgrade() -> None:
    op.drop_table("ingredient_alternative")
