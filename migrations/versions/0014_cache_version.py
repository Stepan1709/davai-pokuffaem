"""Version of the public data: raised by the database when anything shown to guests changes.

Revision ID: 0014
Revises: 0013
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | None = None
depends_on: str | None = None

# table -> events. A new recipe is not public yet, so only its changes count.
TABLES = {
    "recipe": "UPDATE OR DELETE",
    "ingredient": "INSERT OR UPDATE OR DELETE",
    "ingredient_synonym": "INSERT OR UPDATE OR DELETE",
    "ingredient_tag": "INSERT OR UPDATE OR DELETE",
    "tag": "INSERT OR UPDATE OR DELETE",
    "unit": "INSERT OR UPDATE OR DELETE",
    "cuisine": "INSERT OR UPDATE OR DELETE",
    "dish_type": "INSERT OR UPDATE OR DELETE",
    "diet_ban": "INSERT OR UPDATE OR DELETE",
    "substitution": "INSERT OR UPDATE OR DELETE",
    "recipe_search": "INSERT OR UPDATE OR DELETE",
}


def upgrade() -> None:
    table = op.create_table(
        "cache_version",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("version", sa.BigInteger(), nullable=False),
    )
    op.bulk_insert(table, [{"id": 1, "version": 1}])
    op.execute(
        "CREATE FUNCTION bump_cache_version() RETURNS trigger LANGUAGE plpgsql AS $$"
        " BEGIN UPDATE cache_version SET version = version + 1 WHERE id = 1; RETURN NULL; END $$"
    )
    # Deferred to the commit, so that the single row is locked only for a moment.
    for name, events in TABLES.items():
        op.execute(
            f"CREATE CONSTRAINT TRIGGER {name}_cache AFTER {events} ON {name}"
            " DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION bump_cache_version()"
        )


def downgrade() -> None:
    for name in TABLES:
        op.execute(f"DROP TRIGGER {name}_cache ON {name}")
    op.execute("DROP FUNCTION bump_cache_version()")
    op.drop_table("cache_version")
