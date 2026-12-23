from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from redis import Redis

from davai_pokuffaem.main import create_app
from davai_pokuffaem.settings import Settings

from .conftest import Database

pytestmark = pytest.mark.integration

CACHE_DB = 10


@pytest.fixture
def cache_store(settings: Settings) -> Iterator[Redis]:
    server, _, _ = settings.redis_url.get_secret_value().rpartition("/")
    store = Redis.from_url(f"{server}/{CACHE_DB}")
    store.flushdb()
    yield store
    store.flushdb()
    store.close()


def test_pages_are_cached_apart_from_sessions(
    settings: Settings, database: Database, redis: Redis, cache_store: Redis
) -> None:
    server, _, _ = settings.redis_url.get_secret_value().rpartition("/")
    apart = settings.model_copy(update={"cache_redis_url": SecretStr(f"{server}/{CACHE_DB}")})

    with TestClient(create_app(apart), base_url="https://testserver") as client:
        client.get("/api/session")
        assert client.get("/catalog").status_code == 200

    # The cache may be thrown out at any time; the sessions may not.
    assert cache_store.keys("session:*") == [] and cache_store.dbsize() > 0
    kept = [key.decode() for key in redis.keys("*")]
    assert [key for key in kept if key.startswith("session:")]
    assert not [key for key in kept if key.startswith(("catalog", "listing", "recipe"))]
