"""What a person has seen in the feed, kept for two weeks.

Revision ID: 0032
Revises: 0031
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "feed_seen",
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("user.id", ondelete="CASCADE", name=op.f("fk_feed_seen_user_id_user")),
            nullable=False,
        ),
        sa.Column("target_type", sa.String(8), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column(
            "seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("user_id", "target_type", "target_id", name=op.f("pk_feed_seen")),
    )
    op.create_index("ix_feed_seen_seen_at", "feed_seen", ["seen_at"])


def downgrade() -> None:
    op.drop_table("feed_seen")
