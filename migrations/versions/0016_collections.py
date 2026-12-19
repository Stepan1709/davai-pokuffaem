"""Collections of recipes and the birthday of a user.

Revision ID: 0016
Revises: 0015
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column("user", sa.Column("birth_day", sa.SmallInteger()))
    op.add_column("user", sa.Column("birth_month", sa.SmallInteger()))
    op.create_table(
        "collection",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("day", sa.Date()),
        sa.Column("title", sa.String(100), server_default="", nullable=False),
        sa.Column("manual", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index(
        "ix_collection_daily_day",
        "collection",
        ["day"],
        unique=True,
        postgresql_where=sa.text("kind = 'daily'"),
    )
    op.create_index(
        "ix_collection_birthday",
        "collection",
        ["kind"],
        unique=True,
        postgresql_where=sa.text("kind = 'birthday'"),
    )
    op.create_table(
        "collection_item",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("collection_id", sa.Integer(), nullable=False),
        sa.Column("slot", sa.String(16), server_default="", nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("recipe_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["collection_id"],
            ["collection.id"],
            name="fk_collection_item_collection_id_collection",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["recipe_id"],
            ["recipe.id"],
            name="fk_collection_item_recipe_id_recipe",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "collection_id",
            "slot",
            "position",
            name="uq_collection_item_collection_id_slot_position",
        ),
    )
    op.create_index("ix_collection_item_recipe_id", "collection_item", ["recipe_id"])
    # The version of the collections in the cache keys, raised like the others.
    op.execute("INSERT INTO cache_version (id, version) VALUES (3, 1)")
    op.execute(
        "CREATE FUNCTION bump_collections() RETURNS trigger LANGUAGE plpgsql AS $$"
        " BEGIN UPDATE cache_version SET version = version + 1 WHERE id = 3; RETURN NULL; END $$"
    )
    for table in ("collection", "collection_item"):
        op.execute(
            f"CREATE CONSTRAINT TRIGGER {table}_cache AFTER INSERT OR UPDATE OR DELETE ON {table}"
            " DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION bump_collections()"
        )


def downgrade() -> None:
    op.drop_table("collection_item")
    op.drop_table("collection")
    op.execute("DROP FUNCTION bump_collections()")
    op.execute("DELETE FROM cache_version WHERE id = 3")
    op.drop_column("user", "birth_month")
    op.drop_column("user", "birth_day")
