"""An index for the feed: the newest posts without putting all of them in order.

Revision ID: 0047
Revises: 0046
"""

from alembic import op

revision: str = "0047"
down_revision: str | None = "0046"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_index("ix_post_created_at_id", "post", ["created_at", "id"])


def downgrade() -> None:
    op.drop_index("ix_post_created_at_id", "post")
