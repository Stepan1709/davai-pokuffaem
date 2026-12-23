"""A post holds up to three recipes, in the order its author chose.

Revision ID: 0034
Revises: 0033
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "post_recipe",
        sa.Column(
            "post_id",
            sa.Integer(),
            sa.ForeignKey("post.id", ondelete="CASCADE", name=op.f("fk_post_recipe_post_id_post")),
            nullable=False,
        ),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column(
            "recipe_id",
            sa.Integer(),
            sa.ForeignKey(
                "recipe.id", ondelete="CASCADE", name=op.f("fk_post_recipe_recipe_id_recipe")
            ),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("post_id", "position", name=op.f("pk_post_recipe")),
        sa.UniqueConstraint("post_id", "recipe_id", name=op.f("uq_post_recipe_post_id_recipe_id")),
    )
    op.create_index("ix_post_recipe_recipe_id", "post_recipe", ["recipe_id"])
    op.execute(
        "INSERT INTO post_recipe (post_id, position, recipe_id)"
        " SELECT id, 0, recipe_id FROM post WHERE recipe_id IS NOT NULL"
    )
    op.drop_index("ix_post_recipe_id", table_name="post")
    op.drop_column("post", "recipe_id")


def downgrade() -> None:
    op.add_column(
        "post",
        sa.Column(
            "recipe_id",
            sa.Integer(),
            sa.ForeignKey("recipe.id", ondelete="SET NULL", name=op.f("fk_post_recipe_id_recipe")),
            nullable=True,
        ),
    )
    op.create_index("ix_post_recipe_id", "post", ["recipe_id"])
    op.execute(
        "UPDATE post SET recipe_id = pr.recipe_id FROM post_recipe pr"
        " WHERE pr.post_id = post.id AND pr.position = 0"
    )
    op.drop_index("ix_post_recipe_recipe_id", table_name="post_recipe")
    op.drop_table("post_recipe")
