"""Replacements come from authors only: drop those of the model and the opt-out flag.

The model was never switched on outside tests, so no published variant counted on them.

Revision ID: 0022
Revises: 0021
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.execute("DELETE FROM substitution WHERE origin = 'ai'")
    op.execute("DELETE FROM job WHERE kind = 'substitute'")
    op.drop_column("recipe", "single_version")


def downgrade() -> None:
    op.add_column(
        "recipe",
        sa.Column("single_version", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
