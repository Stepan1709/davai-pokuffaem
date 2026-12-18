"""Moderation of recipes and notices on the site.

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column("recipe_revision", sa.Column("note", sa.Text()))
    op.add_column("recipe_revision", sa.Column("ai_verdict", sa.String(16)))
    op.add_column(
        "recipe_revision",
        sa.Column("to_human", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("recipe_revision", sa.Column("submitted_at", sa.DateTime(timezone=True)))
    op.add_column(
        "recipe_revision",
        sa.Column("typos", sa.JSON(), server_default=sa.text("'[]'"), nullable=False),
    )
    op.drop_index("uq_recipe_revision_one_draft", "recipe_revision")
    op.create_index(
        "uq_recipe_revision_one_open",
        "recipe_revision",
        ["recipe_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('draft', 'returned', 'submitted')"),
    )
    op.create_index(
        "ix_recipe_revision_queue",
        "recipe_revision",
        ["submitted_at"],
        postgresql_where=sa.text("status = 'submitted' AND to_human"),
    )
    op.create_table(
        "notification",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("text", sa.String(500), nullable=False),
        sa.Column("link", sa.String(200)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["user_id"], ["user.id"], name="fk_notification_user_id_user", ondelete="CASCADE"
        ),
    )
    op.create_index("ix_notification_user_id", "notification", ["user_id"])


def downgrade() -> None:
    op.drop_table("notification")
    op.drop_index("ix_recipe_revision_queue", "recipe_revision")
    op.drop_index("uq_recipe_revision_one_open", "recipe_revision")
    # Texts waiting for a decision go back to being drafts.
    op.execute(
        "UPDATE recipe_revision SET status = 'draft' WHERE status IN ('submitted', 'returned')"
    )
    op.create_index(
        "uq_recipe_revision_one_draft",
        "recipe_revision",
        ["recipe_id"],
        unique=True,
        postgresql_where=sa.text("status = 'draft'"),
    )
    for column in ("typos", "submitted_at", "to_human", "ai_verdict", "note"):
        op.drop_column("recipe_revision", column)
