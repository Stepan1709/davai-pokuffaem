"""A goal for the year: how many new dishes to cook.

Revision ID: 0049
Revises: 0048
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0049"
down_revision: str | None = "0048"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "year_goal",
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("user.id", ondelete="CASCADE", name=op.f("fk_year_goal_user_id_user")),
            nullable=False,
        ),
        sa.Column("year", sa.SmallInteger(), nullable=False),
        sa.Column("target", sa.SmallInteger(), nullable=False),
        sa.Column("since", sa.Date(), nullable=False),
        sa.Column("base", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("hidden", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("told_half", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("told_done", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("target BETWEEN 1 AND 1000", name=op.f("ck_year_goal_target")),
        sa.PrimaryKeyConstraint("user_id", "year", name=op.f("pk_year_goal")),
    )


def downgrade() -> None:
    op.drop_table("year_goal")
