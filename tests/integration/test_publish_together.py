import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from davai_pokuffaem.catalog import index
from davai_pokuffaem.settings import Settings

from .conftest import Database
from .test_catalog import shelf

pytestmark = pytest.mark.integration

AUTHORS = 6


def test_recipes_published_at_the_same_moment_do_not_lock_each_other(
    client: TestClient, database: Database, settings: Settings
) -> None:
    """Their words for the search are shared, and each takes them in the same order."""
    shelf(client, database)
    # Many common words, and some of its own in each, so that a hash would mix them its own way.
    database.fetch(
        'WITH r AS (INSERT INTO recipe (author_id) SELECT id FROM "user",'
        f" generate_series(1, {AUTHORS}) RETURNING id)"
        " INSERT INTO recipe_search (recipe_id, revision_id, title, document, kcal, protein, fat,"
        " carbs, line_count, tags, ingredient_ids, variant_kinds)"
        " SELECT id, id, 'x', array_to_tsvector(array_agg(w)), 0, 0, 0, 0, 1, '{}', '{}', '{}'"
        " FROM r, LATERAL (SELECT 'word' || n AS w FROM generate_series(1, 1500) n"
        " UNION ALL SELECT 'own' || r.id || '-' || n FROM generate_series(1, r.id * 97) n) words"
        " GROUP BY id"
    )
    ids = [row["recipe_id"] for row in database.fetch("SELECT recipe_id FROM recipe_search")]

    async def publish_all() -> None:
        engine = create_async_engine(settings.database_url.get_secret_value())
        sessions = async_sessionmaker(engine)

        async def publish(recipe_id: int) -> None:
            async with sessions() as db:
                await db.execute(text(index.WORDS_OF_SOME), {"ids": [recipe_id]})
                await db.commit()

        try:
            await asyncio.gather(*(publish(recipe_id) for recipe_id in ids))
        finally:
            await engine.dispose()

    for _ in range(3):
        database.fetch("DELETE FROM search_lexeme")
        asyncio.run(publish_all())

    assert len(database.fetch("SELECT 1 FROM search_lexeme WHERE lexeme LIKE 'word%'")) == 1500
