"""Rebuild the search table of every published recipe: `python -m davai_pokuffaem.catalog.reindex`.

Needed after a bulk change of the directory (synonyms, tags) or when search was added to a
database that already had recipes.
"""

import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from davai_pokuffaem.catalog import index
from davai_pokuffaem.settings import Settings


async def main() -> None:
    engine = create_async_engine(Settings().database_url.get_secret_value())
    try:
        async with async_sessionmaker(engine)() as db:
            await index.reindex(db, None)
            await db.commit()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
