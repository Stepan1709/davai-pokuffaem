import asyncio
import os
from pathlib import Path

import asyncpg
import pytest
from alembic.config import Config

from davai_pokuffaem.settings import Settings

TEST_DB = "davai_test"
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
    return Settings(app_env="test")


@pytest.fixture(scope="session")
def alembic_config(settings: Settings) -> Config:
    return Config(str(ROOT / "alembic.ini"))
