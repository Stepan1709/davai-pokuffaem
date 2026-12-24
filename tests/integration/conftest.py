import asyncio
import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import asyncpg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from davai_pokuffaem import worker
from davai_pokuffaem.catalog import index
from davai_pokuffaem.core import queue
from davai_pokuffaem.main import create_app
from davai_pokuffaem.settings import Settings

# Parts of the suite started at the same time (TEST_PART=1..4) keep to their own databases.
TEST_PART = int(os.environ.get("TEST_PART", "0"))
TEST_DB = f"davai_test_part{TEST_PART}" if TEST_PART else "davai_test"
TEST_REDIS_DB = 15 - TEST_PART
ROOT = Path(__file__).parents[2]


async def _ensure_database(admin_dsn: str) -> None:
    connection = await asyncpg.connect(admin_dsn)
    try:
        exists = await connection.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", TEST_DB)
        if not exists:
            await connection.execute(f'CREATE DATABASE "{TEST_DB}"')
    finally:
        await connection.close()


@pytest.fixture(scope="session")
def settings() -> Settings:
    """Settings that point at a dedicated test database."""
    base = Settings().database_url.get_secret_value()
    server, _, _ = base.rpartition("/")
    asyncio.run(_ensure_database(base.replace("+asyncpg", "")))
    os.environ["DATABASE_URL"] = f"{server}/{TEST_DB}"
    redis_server, _, _ = Settings().redis_url.get_secret_value().rpartition("/")
    os.environ["REDIS_URL"] = f"{redis_server}/{TEST_REDIS_DB}"
    # The fake AI is the one the tests talk to; tests of the switched-off AI make their own.
    return Settings(app_env="test", ai_provider="fake", storage="memory")


@pytest.fixture(scope="session")
def alembic_config(settings: Settings) -> Config:
    return Config(str(ROOT / "alembic.ini"))


async def _execute(dsn: str, sql: str) -> list[asyncpg.Record]:
    connection = await asyncpg.connect(dsn)
    try:
        return await connection.fetch(sql)
    finally:
        await connection.close()


class Database:
    """Direct access to the test database, to check what the application stored."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._dsn = settings.database_url.get_secret_value().replace("+asyncpg", "")

    def run_jobs(self) -> None:
        """Do what the worker process does, until the queue is empty."""

        async def drain() -> None:
            engine = create_async_engine(self.settings.database_url.get_secret_value())
            try:
                sessions = async_sessionmaker(engine, expire_on_commit=False)
                handlers = worker.handlers(self.settings, sessions)
                while await queue.run_once(sessions, handlers):
                    pass
            finally:
                await engine.dispose()

        asyncio.run(drain())

    def complete(self) -> None:
        """Give every revision what a complete card has: a cuisine, a step and a photo."""
        self.fetch(
            "UPDATE recipe_revision SET cuisine_id = coalesce(cuisine_id, 1),"
            " nutrition_missing = '[]'"
        )
        self.fetch(
            "INSERT INTO recipe_step (revision_id, position, text) SELECT id, 0, 'Шаг.'"
            " FROM recipe_revision r WHERE NOT EXISTS"
            " (SELECT 1 FROM recipe_step s WHERE s.revision_id = r.id)"
        )
        self.fetch(
            "INSERT INTO recipe_photo (revision_id, position, key, width, height)"
            " SELECT id, 0, 'photo' || id, 100, 100 FROM recipe_revision r WHERE NOT EXISTS"
            " (SELECT 1 FROM recipe_photo p WHERE p.revision_id = r.id)"
        )

    def reindex(self) -> None:
        """Rebuild the search table of every published recipe."""

        async def run() -> None:
            engine = create_async_engine(self.settings.database_url.get_secret_value())
            try:
                async with async_sessionmaker(engine)() as db:
                    await index.reindex(db, None)
                    await db.commit()
            finally:
                await engine.dispose()

        asyncio.run(run())

    def fetch(self, sql: str) -> list[asyncpg.Record]:
        # In its own thread, so that async scenarios can call it too.
        with ThreadPoolExecutor(1) as pool:
            return pool.submit(asyncio.run, _execute(self._dsn, sql)).result()


@pytest.fixture
def database(settings: Settings, alembic_config: Config) -> Database:
    command.upgrade(alembic_config, "head")
    database = Database(settings)
    database.fetch(
        'TRUNCATE "user", job, site_setting, audit_log, search_lexeme, collection, ai_call,'
        " challenge, view_hour RESTART IDENTITY CASCADE"
    )
    # Rows the migration seeds stay; rows that tests added do not.
    database.fetch("DELETE FROM cuisine WHERE id > 16")
    database.fetch("DELETE FROM dish_type WHERE id > 6")
    return database


@pytest.fixture
def redis(settings: Settings) -> Iterator[Redis]:
    client = Redis.from_url(settings.redis_url.get_secret_value())
    client.flushdb()
    yield client
    client.close()


@pytest.fixture
def client(settings: Settings, database: Database, redis: Redis) -> Iterator[TestClient]:
    # https, so that the Secure session cookie is sent back.
    with TestClient(create_app(settings), base_url="https://testserver") as client:
        yield client
