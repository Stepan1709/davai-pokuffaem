"""Server-side sessions: the cookie holds a random id, the data lives in Redis."""

import json
import logging
import secrets
from collections.abc import Awaitable
from dataclasses import dataclass, field
from typing import cast

from fastapi import Request, Response
from redis.asyncio import Redis
from redis.exceptions import RedisError

COOKIE_NAME = "session"
GUEST_TTL_SECONDS = 24 * 60 * 60
# From the last visit, not from signing in; a visit is noted once a day.
USER_TTL_SECONDS = 30 * 24 * 60 * 60
RENEW_SECONDS = 24 * 60 * 60

logger = logging.getLogger(__name__)


@dataclass
class Session:
    id: str
    csrf_token: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    user_id: int | None = None


def _key(session_id: str) -> str:
    return f"session:{session_id}"


def _index_key(user_id: int) -> str:
    return f"user_sessions:{user_id}"


async def load_session(request: Request) -> Session | None:
    session_id = request.cookies.get(COOKIE_NAME)
    if not session_id:
        return None
    raw = await request.app.state.redis.get(_key(session_id))
    if raw is None:
        return None
    return Session(id=session_id, **json.loads(raw))


async def current_session(request: Request) -> Session | None:
    """For reading pages: without Redis the visitor is simply a guest."""
    try:
        return await load_session(request)
    except RedisError:
        logger.warning("session store unavailable, serving as a guest", exc_info=True)
        return None


async def create_session(redis: Redis, response: Response, user_id: int | None = None) -> Session:
    session = Session(id=secrets.token_urlsafe(32), user_id=user_id)
    ttl = GUEST_TTL_SECONDS if user_id is None else USER_TTL_SECONDS
    data = json.dumps({"csrf_token": session.csrf_token, "user_id": session.user_id})
    async with redis.pipeline() as pipeline:
        pipeline.set(_key(session.id), data, ex=ttl)
        if user_id is not None:
            # Lets a password change sign the user out everywhere.
            pipeline.sadd(_index_key(user_id), session.id)
            pipeline.expire(_index_key(user_id), ttl)
        await pipeline.execute()
    _give_cookie(response, session.id, ttl)
    return session


def _give_cookie(response: Response, session_id: str, ttl: int) -> None:
    response.set_cookie(
        COOKIE_NAME, session_id, max_age=ttl, httponly=True, secure=True, samesite="lax"
    )


async def renew_session(redis: Redis, response: Response, session: Session) -> None:
    """The visit of a signed-in user starts the time of the session again, here and there."""
    if session.user_id is None:
        return
    left = await redis.ttl(_key(session.id))
    if left > USER_TTL_SECONDS - RENEW_SECONDS:
        return
    # Only prolongs: a session closed at this very moment must not come back.
    if not await redis.expire(_key(session.id), USER_TTL_SECONDS):
        return
    async with redis.pipeline() as pipeline:
        pipeline.sadd(_index_key(session.user_id), session.id)
        pipeline.expire(_index_key(session.user_id), USER_TTL_SECONDS)
        await pipeline.execute()
    _give_cookie(response, session.id, USER_TTL_SECONDS)


async def delete_session(redis: Redis, session: Session) -> None:
    async with redis.pipeline() as pipeline:
        pipeline.delete(_key(session.id))
        if session.user_id is not None:
            pipeline.srem(_index_key(session.user_id), session.id)
        await pipeline.execute()


async def delete_user_sessions(redis: Redis, user_id: int) -> None:
    ids = await cast(Awaitable[set[bytes]], redis.smembers(_index_key(user_id)))
    await redis.delete(_index_key(user_id), *(_key(i.decode()) for i in ids))
