"""Reset only what a change can be seen in: a version per recipe page, one for the lists and
one for the directory that both show.

Revision ID: 0015
Revises: 0014
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | None = None
depends_on: str | None = None

# The triggers of 0014: any of these tables reset everything.
OLD = (
    "recipe",
    "ingredient",
    "ingredient_synonym",
    "ingredient_tag",
    "tag",
    "unit",
    "cuisine",
    "dish_type",
    "diet_ban",
    "substitution",
    "recipe_search",
)
ALL = "INSERT OR UPDATE OR DELETE"
# Names that lists and pages both show; changed by an administrator, rarely.
DIRECTORY = ("unit", "cuisine", "dish_type", "diet_ban")
PUBLIC_COLUMNS = ("hidden", "slug", "published_revision_id")

FUNCTIONS = {
    "bump_lists": "UPDATE cache_version SET version = version + 1 WHERE id = 1;",
    "bump_directory": "UPDATE cache_version SET version = version + 1 WHERE id = 2;",
    "bump_pages_of_product": (
        "UPDATE recipe SET page_version = page_version + 1 WHERE published_revision_id IN ("
        " SELECT revision_id FROM recipe_ingredient WHERE ingredient_id = NEW.id"
        " UNION SELECT revision_id FROM substitution WHERE ingredient_id = NEW.id);"
    ),
    "bump_page_of_substitution": (
        "UPDATE recipe SET page_version = page_version + 1 WHERE published_revision_id ="
        " CASE TG_OP WHEN 'DELETE' THEN OLD.revision_id ELSE NEW.revision_id END;"
    ),
    "bump_page_of_revision": (
        "UPDATE recipe SET page_version = page_version + 1 WHERE published_revision_id = NEW.id;"
    ),
}


def _deferred(name: str, table: str, events: str, function: str, when: str = "") -> None:
    """Run at the commit, so that the version rows are locked only for a moment."""
    op.execute(
        f"CREATE CONSTRAINT TRIGGER {name} AFTER {events} ON {table}"
        f" DEFERRABLE INITIALLY DEFERRED FOR EACH ROW {when} EXECUTE FUNCTION {function}()"
    )


def upgrade() -> None:
    for table in OLD:
        op.execute(f"DROP TRIGGER {table}_cache ON {table}")
    op.execute("DROP FUNCTION bump_cache_version()")
    op.add_column(
        "recipe",
        sa.Column("page_version", sa.BigInteger(), server_default=sa.text("1"), nullable=False),
    )
    op.execute("INSERT INTO cache_version (id, version) VALUES (2, 1)")
    for name, body in FUNCTIONS.items():
        op.execute(
            f"CREATE FUNCTION {name}() RETURNS trigger LANGUAGE plpgsql AS $$"
            f" BEGIN {body} RETURN NULL; END $$"
        )
    op.execute(
        "CREATE FUNCTION bump_own_page() RETURNS trigger LANGUAGE plpgsql AS $$"
        " BEGIN NEW.page_version := OLD.page_version + 1; RETURN NEW; END $$"
    )

    changed = " OR ".join(f"OLD.{c} IS DISTINCT FROM NEW.{c}" for c in PUBLIC_COLUMNS)
    op.execute(
        f"CREATE TRIGGER recipe_page_cache BEFORE UPDATE ON recipe FOR EACH ROW WHEN ({changed})"
        " EXECUTE FUNCTION bump_own_page()"
    )
    # Lists: the set of public recipes or what their cards show.
    _deferred(
        "recipe_lists_cache", "recipe", f"UPDATE OF {', '.join(PUBLIC_COLUMNS)}", "bump_lists"
    )
    _deferred("search_lists_cache", "recipe_search", ALL, "bump_lists")
    for table in DIRECTORY:
        _deferred(f"{table}_cache", table, ALL, "bump_directory")
    # Pages: only those that show the changed thing.
    _deferred(
        "ingredient_cache",
        "ingredient",
        "UPDATE",
        "bump_pages_of_product",
        "WHEN (OLD.name IS DISTINCT FROM NEW.name)",
    )
    _deferred("substitution_cache", "substitution", ALL, "bump_page_of_substitution")
    _deferred(
        "revision_cache",
        "recipe_revision",
        "UPDATE",
        "bump_page_of_revision",
        "WHEN (NEW.status = 'published')",
    )


def downgrade() -> None:
    triggers = [
        ("recipe_page_cache", "recipe"),
        ("recipe_lists_cache", "recipe"),
        ("search_lists_cache", "recipe_search"),
        *((f"{table}_cache", table) for table in DIRECTORY),
        ("ingredient_cache", "ingredient"),
        ("substitution_cache", "substitution"),
        ("revision_cache", "recipe_revision"),
    ]
    for name, table in triggers:
        op.execute(f"DROP TRIGGER {name} ON {table}")
    for name in (*FUNCTIONS, "bump_own_page"):
        op.execute(f"DROP FUNCTION {name}()")
    op.execute("DELETE FROM cache_version WHERE id = 2")
    op.drop_column("recipe", "page_version")
    op.execute(
        "CREATE FUNCTION bump_cache_version() RETURNS trigger LANGUAGE plpgsql AS $$"
        " BEGIN UPDATE cache_version SET version = version + 1 WHERE id = 1; RETURN NULL; END $$"
    )
    for table in OLD:
        events = "UPDATE OR DELETE" if table == "recipe" else ALL
        _deferred(f"{table}_cache", table, events, "bump_cache_version")
