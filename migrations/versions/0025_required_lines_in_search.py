"""Search keeps the tags and products of the lines that are not optional, for the filters.

Revision ID: 0025
Revises: 0024
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "recipe_search",
        sa.Column("required_tags", ARRAY(sa.String()), server_default="{}", nullable=False),
    )
    op.add_column(
        "recipe_search",
        sa.Column(
            "required_ingredient_ids", ARRAY(sa.Integer()), server_default="{}", nullable=False
        ),
    )
    op.execute(
        """
        UPDATE recipe_search rs SET
            required_tags = coalesce((
                SELECT array_agg(DISTINCT t.code) FROM recipe_ingredient ri
                JOIN ingredient_tag it ON it.ingredient_id = ri.ingredient_id
                JOIN tag t ON t.id = it.tag_id
                WHERE ri.revision_id = rs.revision_id AND NOT ri.optional
            ), '{}'),
            required_ingredient_ids = coalesce((
                SELECT array_agg(DISTINCT x) FROM recipe_ingredient ri
                JOIN ingredient i ON i.id = ri.ingredient_id,
                LATERAL unnest(ARRAY[i.id, i.parent_id]) x
                WHERE ri.revision_id = rs.revision_id AND NOT ri.optional AND x IS NOT NULL
            ), '{}')
        """
    )


def downgrade() -> None:
    op.drop_column("recipe_search", "required_ingredient_ids")
    op.drop_column("recipe_search", "required_tags")
