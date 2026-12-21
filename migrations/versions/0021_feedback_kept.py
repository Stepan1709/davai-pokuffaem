"""Feedback outlives the account; the question to users; no contact field.

Revision ID: 0021
Revises: 0020
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.drop_column("feedback", "contact")
    op.drop_constraint("fk_feedback_user_id_user", "feedback", type_="foreignkey")
    op.create_foreign_key(
        "fk_feedback_user_id_user", "feedback", "user", ["user_id"], ["id"], ondelete="SET NULL"
    )
    op.add_column("user", sa.Column("feedback_asked_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("user", "feedback_asked_at")
    op.drop_constraint("fk_feedback_user_id_user", "feedback", type_="foreignkey")
    op.create_foreign_key(
        "fk_feedback_user_id_user", "feedback", "user", ["user_id"], ["id"], ondelete="CASCADE"
    )
    op.add_column(
        "feedback", sa.Column("contact", sa.String(200), server_default="", nullable=False)
    )
