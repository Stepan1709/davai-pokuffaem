"""Publication without review: reports with a reason from a list hide what is wrong.

Revisions that waited for a person go back to their authors as drafts, to be sent again.

Revision ID: 0024
Revises: 0023
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.execute(
        "UPDATE recipe_revision SET status = 'draft', submitted_at = NULL"
        " WHERE status = 'submitted'"
    )
    op.execute("DELETE FROM job WHERE kind = 'moderate_recipe'")
    op.drop_index("ix_recipe_revision_queue", table_name="recipe_revision")
    op.drop_column("recipe_revision", "to_human")
    op.drop_column("recipe_revision", "ai_verdict")

    op.add_column(
        "report",
        sa.Column("target_type", sa.String(16), server_default="recipe", nullable=False),
    )
    op.add_column(
        "report", sa.Column("reason_code", sa.String(16), server_default="other", nullable=False)
    )
    op.add_column("report", sa.Column("comment", sa.String(200)))
    op.execute("UPDATE report SET comment = left(reason, 200)")
    op.alter_column("report", "reason_code", server_default=None)
    op.drop_column("report", "reason")

    op.execute(
        "UPDATE site_setting SET key = 'report_threshold_recipe' WHERE key = 'report_threshold'"
    )
    op.execute("DELETE FROM site_setting WHERE key = 'moderation_mode'")


def downgrade() -> None:
    op.execute(
        "UPDATE site_setting SET key = 'report_threshold' WHERE key = 'report_threshold_recipe'"
    )
    op.add_column("report", sa.Column("reason", sa.String(500), server_default="", nullable=False))
    op.execute("UPDATE report SET reason = coalesce(comment, reason_code)")
    op.drop_column("report", "comment")
    op.drop_column("report", "reason_code")
    op.drop_column("report", "target_type")
    op.add_column("recipe_revision", sa.Column("ai_verdict", sa.String(16)))
    op.add_column(
        "recipe_revision",
        sa.Column("to_human", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_index(
        "ix_recipe_revision_queue",
        "recipe_revision",
        ["submitted_at"],
        postgresql_where=sa.text("status = 'submitted' AND to_human"),
    )
