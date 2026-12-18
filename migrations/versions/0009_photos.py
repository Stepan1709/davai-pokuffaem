"""Photos of dishes and of steps.

Revision ID: 0009
Revises: 0008
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "recipe_photo",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("revision_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(22), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["revision_id"],
            ["recipe_revision.id"],
            name="fk_recipe_photo_revision_id_recipe_revision",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_recipe_photo_revision_id", "recipe_photo", ["revision_id"])
    op.create_index("ix_recipe_photo_key", "recipe_photo", ["key"])
    op.add_column("recipe_step", sa.Column("photo_key", sa.String(22)))
    op.create_index("ix_recipe_step_photo_key", "recipe_step", ["photo_key"])


def downgrade() -> None:
    op.drop_index("ix_recipe_step_photo_key", "recipe_step")
    op.drop_column("recipe_step", "photo_key")
    op.drop_table("recipe_photo")
