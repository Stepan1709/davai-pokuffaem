import asyncio

import asyncpg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr

from davai_pokuffaem.main import create_app
from davai_pokuffaem.settings import Settings

from .conftest import Database

pytestmark = pytest.mark.integration


def test_migrations_apply_from_scratch(settings: Settings, alembic_config: Config) -> None:
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")
    command.check(alembic_config)

    async def extensions() -> set[str]:
        dsn = settings.database_url.get_secret_value().replace("+asyncpg", "")
        connection = await asyncpg.connect(dsn)
        try:
            return {
                row["extname"] for row in await connection.fetch("SELECT extname FROM pg_extension")
            }
        finally:
            await connection.close()

    assert {"pg_trgm", "fuzzystrmatch"} <= asyncio.run(extensions())


def test_health_reports_ok_when_dependencies_answer(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"database": "ok", "redis": "ok"}


@pytest.mark.parametrize(
    ("override", "failed"),
    [
        ({"database_url": SecretStr("postgresql+asyncpg://x:x@127.0.0.1:1/x")}, "database"),
        ({"redis_url": SecretStr("redis://127.0.0.1:1/0")}, "redis"),
    ],
)
def test_health_returns_503_when_a_dependency_is_down(
    settings: Settings, override: dict[str, SecretStr], failed: str
) -> None:
    with TestClient(create_app(settings.model_copy(update=override))) as client:
        response = client.get("/health")

    assert response.status_code == 503
    assert response.json()[failed] == "unavailable"


def test_home_page_is_rendered(settings: Settings, database: Database) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.get("/")
        styles = client.get("/static/app.css")

    assert response.status_code == 200
    assert '<html lang="ru">' in response.text
    assert "Давай покуфаем" in response.text
    assert styles.status_code == 200
