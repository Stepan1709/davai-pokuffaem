"""Challenges and their results.

Revision ID: 0038
Revises: 0037
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0038"
down_revision: str | None = "0037"
branch_labels: str | None = None
depends_on: str | None = None


def _list(name: str, kind: sa.types.TypeEngine[object]) -> sa.Column[object]:
    return sa.Column(name, sa.ARRAY(kind), server_default=sa.text("'{}'"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "challenge",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(100), nullable=False),
        sa.Column("description", sa.String(1000), server_default="", nullable=False),
        sa.Column("badge", sa.String(16), nullable=False),
        sa.Column("shared", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("target", sa.Integer(), nullable=False),
        sa.Column("starts", sa.Date(), nullable=False),
        sa.Column("ends", sa.Date(), nullable=False),
        sa.Column("mode", sa.String(8), server_default="", nullable=False),
        _list("product_ids", sa.Integer()),
        _list("tag_ids", sa.Integer()),
        _list("cuisine_ids", sa.Integer()),
        _list("dish_type_ids", sa.Integer()),
        _list("words", sa.String(50)),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_challenge")),
    )
    op.create_index(op.f("ix_challenge_ends"), "challenge", ["ends"])
    op.create_table(
        "challenge_result",
        sa.Column(
            "challenge_id",
            sa.Integer(),
            sa.ForeignKey(
                "challenge.id",
                ondelete="CASCADE",
                name=op.f("fk_challenge_result_challenge_id_challenge"),
            ),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey(
                "user.id", ondelete="CASCADE", name=op.f("fk_challenge_result_user_id_user")
            ),
            nullable=False,
        ),
        sa.Column("dishes", sa.Integer(), nullable=False),
        sa.Column("reached_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("done", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("told", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.PrimaryKeyConstraint("challenge_id", "user_id", name=op.f("pk_challenge_result")),
    )
    op.create_index(op.f("ix_challenge_result_user_id"), "challenge_result", ["user_id"])


def downgrade() -> None:
    op.drop_table("challenge_result")
    op.drop_table("challenge")
