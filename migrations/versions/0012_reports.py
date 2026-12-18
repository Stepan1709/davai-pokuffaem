"""Complaints about recipes.

Revision ID: 0012
Revises: 0011
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "report",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("recipe_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer()),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["recipe_id"], ["recipe.id"], name="fk_report_recipe_id_recipe", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["user.id"], name="fk_report_user_id_user", ondelete="SET NULL"
        ),
        sa.UniqueConstraint("recipe_id", "user_id", name="uq_report_recipe_id_user_id"),
    )
    op.create_index("ix_report_recipe_id", "report", ["recipe_id"])


def downgrade() -> None:
    op.drop_table("report")
