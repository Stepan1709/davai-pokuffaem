import asyncio
import time
from collections.abc import Awaitable, Callable

import pytest
from fastapi import Response
from fastapi.testclient import TestClient
from redis import Redis
from redis.asyncio import Redis as AsyncRedis

from davai_pokuffaem.core import sessions
from davai_pokuffaem.core.sessions import USER_TTL_SECONDS, Session, renew_session
from davai_pokuffaem.settings import Settings

from .conftest import Database
from .forms import is_logged_in, logout
from .test_ingredients import sign_up

pytestmark = pytest.mark.integration

DAY = 24 * 60 * 60


def signed_in(client: TestClient, database: Database, redis: Redis) -> tuple[str, str]:
    """The keys of the session and of the list of sessions of its user."""
    sign_up(client, database, "anna@example.com")
    return f"session:{client.cookies['session']}", str(redis.keys("user_sessions:*")[0].decode())


def pass_days(redis: Redis, days: int, *keys: str) -> None:
    for key in keys:
        redis.expire(key, USER_TTL_SECONDS - days * DAY)


def test_a_visit_starts_the_thirty_days_again(
    client: TestClient, database: Database, redis: Redis
) -> None:
    session, index = signed_in(client, database, redis)
    pass_days(redis, 29, session, index)
    before = client.cookies["session"]

    response = client.get("/api/session")

    assert redis.ttl(session) > USER_TTL_SECONDS - 60
    # Without it a changed password would not end this session.
    assert redis.ttl(index) > USER_TTL_SECONDS - 60
    cookie = response.headers["set-cookie"]
    assert f"session={before};" in cookie and f"Max-Age={USER_TTL_SECONDS}" in cookie
    assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=lax" in cookie


def test_it_is_renewed_once_a_day_at_most(
    client: TestClient, database: Database, redis: Redis
) -> None:
    session, _ = signed_in(client, database, redis)
    redis.expire(session, USER_TTL_SECONDS - DAY + 600)

    response = client.get("/api/session")

    assert "set-cookie" not in response.headers
    assert redis.ttl(session) <= USER_TTL_SECONDS - DAY + 600


def test_a_guest_keeps_a_day(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    token = client.get("/api/session").json()["csrf_token"]
    now = time.time()
    monkeypatch.setattr(sessions.time, "time", lambda: now + DAY - 60)

    again = client.get("/api/session")

    # The same session until its day is over, and a visit does not prolong it.
    assert again.json()["csrf_token"] == token and "set-cookie" not in again.headers


def test_sign_out_after_a_renewal_ends_it(
    client: TestClient, database: Database, redis: Redis
) -> None:
    session, index = signed_in(client, database, redis)
    pass_days(redis, 5, session, index)

    logout(client)

    assert not redis.exists(session) and not is_logged_in(client)


def test_a_session_closed_meanwhile_does_not_come_back(settings: Settings, redis: Redis) -> None:
    async def scenario(run: Callable[[AsyncRedis], Awaitable[None]]) -> None:
        connection = AsyncRedis.from_url(settings.redis_url.get_secret_value())
        try:
            await run(connection)
        finally:
            await connection.aclose()

    async def renew(connection: AsyncRedis) -> None:
        response = Response()
        await renew_session(connection, response, Session(id="closed", user_id=1))
        assert "set-cookie" not in response.headers

    asyncio.run(scenario(renew))

    assert redis.keys("*session*") == []


def test_guests_take_no_memory(client: TestClient, redis: Redis) -> None:
    for _ in range(20):
        client.cookies.clear()
        assert client.get("/api/session").json()["user"] is None

    assert redis.keys("*") == [b"guest:secret"]


def test_a_guest_session_cannot_be_made_up(client: TestClient, redis: Redis) -> None:
    token = client.get("/api/session").json()["csrf_token"]
    real = client.cookies["session"]
    kind, at, name, sign = real.split(".")
    # It is the same visitor while the cookie is whole.
    assert client.get("/api/session").json()["csrf_token"] == token

    for made_up in (
        f"{kind}.{at}.{name}x.{sign}",
        f"{kind}.{int(at) + 9}.{name}.{sign}",
        f"{kind}.{at}.{name}.",
        f"{kind}.{at}",
        "guest.",
        "guest.x.y.z",
    ):
        client.cookies.clear()
        client.cookies.set("session", made_up)
        reply = client.get("/api/session")
        assert reply.json()["csrf_token"] != token and "set-cookie" in reply.headers, made_up


def test_a_guest_session_ends_in_a_day(
    client: TestClient, redis: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = client.get("/api/session").json()["csrf_token"]
    now = time.time()
    monkeypatch.setattr(sessions.time, "time", lambda: now + DAY + 1)

    assert client.get("/api/session").json()["csrf_token"] != token
