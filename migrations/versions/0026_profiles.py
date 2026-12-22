"""Public profiles: a nickname, a name, a few words, an avatar and a closed flag.

Accounts that exist get a nickname from their address (or "cook" and their number).

Revision ID: 0026
Revises: 0025
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column("user", sa.Column("handle", sa.String(30)))
    op.add_column("user", sa.Column("display_name", sa.String(50)))
    op.add_column("user", sa.Column("bio", sa.String(300)))
    op.add_column("user", sa.Column("avatar_key", sa.String(32)))
    op.add_column(
        "user",
        sa.Column("default_avatar", sa.SmallInteger(), server_default="1", nullable=False),
    )
    op.add_column(
        "user", sa.Column("closed", sa.Boolean(), server_default=sa.false(), nullable=False)
    )
    op.execute(
        """
        WITH base AS (
            SELECT id, left(regexp_replace(lower(coalesce(split_part(email, '@', 1), '')),
                '[^a-z0-9_]', '', 'g'), 20) AS name
            FROM "user"
        ), ranked AS (
            SELECT id, name, row_number() OVER (PARTITION BY name ORDER BY id) AS n FROM base
        )
        UPDATE "user" u SET
            handle = CASE
                WHEN r.name !~ '^[a-z]' OR length(r.name) < 3 THEN 'cook' || u.id
                WHEN r.n > 1 THEN r.name || u.id
                ELSE r.name
            END,
            default_avatar = 1 + u.id % 16
        FROM ranked r WHERE r.id = u.id
        """
    )
    op.alter_column("user", "handle", nullable=False)
    op.create_unique_constraint(op.f("uq_user_handle"), "user", ["handle"])
    op.create_check_constraint("handle_form", "user", "handle ~ '^[a-z][a-z0-9_]{2,29}$'")
    op.create_check_constraint("default_avatar", "user", "default_avatar BETWEEN 1 AND 16")


def downgrade() -> None:
    op.drop_constraint("default_avatar", "user", type_="check")
    op.drop_constraint("handle_form", "user", type_="check")
    op.drop_constraint(op.f("uq_user_handle"), "user", type_="unique")
    for column in ("closed", "default_avatar", "avatar_key", "bio", "display_name", "handle"):
        op.drop_column("user", column)
