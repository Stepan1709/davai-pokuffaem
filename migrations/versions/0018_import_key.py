"""The code of the file row a recipe was loaded from.

Revision ID: 0018
Revises: 0017
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column("recipe", sa.Column("import_key", sa.String(64)))
    op.create_unique_constraint("uq_recipe_import_key", "recipe", ["import_key"])


def downgrade() -> None:
    op.drop_constraint("uq_recipe_import_key", "recipe")
    op.drop_column("recipe", "import_key")
