"""Fixed-window rate limits counted in Redis."""

import hashlib
from dataclasses import dataclass

from fastapi import HTTPException, status
from redis.asyncio import Redis


@dataclass(frozen=True)
class Limit:
    name: str
    attempts: int
    window_seconds: int


def _key(limit: Limit, subject: str) -> str:
    # Hashed, so that addresses and e-mails are not readable in Redis.
    return f"limit:{limit.name}:{hashlib.sha256(subject.encode()).hexdigest()}"


async def clear(redis: Redis, limit: Limit, subject: str) -> None:
    await redis.delete(_key(limit, subject))


async def enforce(redis: Redis, limit: Limit, subject: str) -> None:
    """Count one attempt and raise 429 once the window is used up."""
    key = _key(limit, subject)
    async with redis.pipeline() as pipeline:
        pipeline.incr(key)
        pipeline.expire(key, limit.window_seconds, nx=True)
        pipeline.ttl(key)
        count, _, ttl = await pipeline.execute()
    if count > limit.attempts:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Слишком много попыток. Попробуйте позже.",
            headers={"Retry-After": str(max(ttl, 1))},
        )
