"""Sessions. Of a signed-in person the cookie holds a random id and the data lives in Redis.

A guest has nothing to keep but a token for forms, so their session is all in the cookie, signed:
however many visitors come, they take no memory.
"""

import hashlib
import hmac
import json
import logging
import secrets
import time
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
_GUEST = "guest"
_SIGNED_WITH = "guest:secret"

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


async def _secret(redis: Redis) -> bytes:
    """What guests are signed with. Made once and shared by all processes of the site."""
    while (found := await redis.get(_SIGNED_WITH)) is None:
        await redis.set(_SIGNED_WITH, secrets.token_hex(32), nx=True)
    return found if isinstance(found, bytes) else found.encode()


def _signed(secret: bytes, what: str) -> str:
    return hmac.new(secret, what.encode(), hashlib.sha256).hexdigest()


async def anonymous(redis: Redis, address: str) -> str:
    """The address of a guest as a sign that tells one from another and does not name them."""
    return _signed(await _secret(redis), f"address:{address}")[:24]


def _guest(secret: bytes, body: str) -> Session:
    return Session(f"{body}.{_signed(secret, body)}", _signed(secret, f"csrf:{body}"))


async def _load_guest(redis: Redis, session_id: str) -> Session | None:
    body, _, _ = session_id.rpartition(".")
    parts = body.split(".")
    if len(parts) != 3 or not parts[1].isascii() or not parts[1].isdecimal():
        return None
    session = _guest(await _secret(redis), body)
    if not hmac.compare_digest(session.id.encode(), session_id.encode()):
        return None
    return session if time.time() - int(parts[1]) < GUEST_TTL_SECONDS else None


async def load_session(request: Request) -> Session | None:
    session_id = request.cookies.get(COOKIE_NAME)
    if not session_id:
        return None
    if session_id.startswith(f"{_GUEST}."):
        return await _load_guest(request.app.state.redis, session_id)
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
    if user_id is None:
        body = f"{_GUEST}.{int(time.time())}.{secrets.token_urlsafe(16)}"
        guest = _guest(await _secret(redis), body)
        _give_cookie(response, guest.id, GUEST_TTL_SECONDS)
        return guest
    session = Session(id=secrets.token_urlsafe(32), user_id=user_id)
    data = json.dumps({"csrf_token": session.csrf_token, "user_id": session.user_id})
    async with redis.pipeline() as pipeline:
        pipeline.set(_key(session.id), data, ex=USER_TTL_SECONDS)
        # Lets a password change sign the user out everywhere.
        pipeline.sadd(_index_key(user_id), session.id)
        pipeline.expire(_index_key(user_id), USER_TTL_SECONDS)
        await pipeline.execute()
    _give_cookie(response, session.id, USER_TTL_SECONDS)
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
