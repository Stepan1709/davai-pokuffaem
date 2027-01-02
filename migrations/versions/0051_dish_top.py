"""The order of dishes one has cooked, and what of the taste others may see.

Revision ID: 0051
Revises: 0050
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0051"
down_revision: str | None = "0050"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column("dish_opinion", sa.Column("place", sa.SmallInteger(), nullable=True))
    op.create_table(
        "taste_sharing",
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey(
                "user.id", ondelete="CASCADE", name=op.f("fk_taste_sharing_user_id_user")
            ),
            nullable=False,
        ),
        sa.Column("top", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("alike", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_taste_sharing")),
    )


def downgrade() -> None:
    op.drop_table("taste_sharing")
    op.drop_column("dish_opinion", "place")
