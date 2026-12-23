"""Fixed-window rate limits counted in Redis."""

import hashlib
from dataclasses import dataclass

from fastapi import HTTPException, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.core.site_settings import Number, get_number


@dataclass(frozen=True)
class Rule:
    name: str
    # The number of attempts is set by the administrator.
    attempts: Number
    window_seconds: int


def _key(rule: Rule, subject: str) -> str:
    # Hashed, so that addresses and e-mails are not readable in Redis.
    return f"limit:{rule.name}:{hashlib.sha256(subject.encode()).hexdigest()}"


async def clear(redis: Redis, rule: Rule, subject: str) -> None:
    await redis.delete(_key(rule, subject))


async def enforce(redis: Redis, rule: Rule, attempts: int, subject: str) -> None:
    """Count one attempt and raise 429 once the window is used up."""
    key = _key(rule, subject)
    async with redis.pipeline() as pipeline:
        pipeline.incr(key)
        pipeline.expire(key, rule.window_seconds, nx=True)
        pipeline.ttl(key)
        count, _, ttl = await pipeline.execute()
    if count > attempts:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Слишком много попыток. Попробуйте позже.",
            headers={"Retry-After": str(max(ttl, 1))},
        )


async def enforce_set(redis: Redis, db: AsyncSession, rule: Rule, subject: str) -> None:
    """The same with the number of attempts the administrator has set."""
    await enforce(redis, rule, await get_number(db, rule.attempts), subject)
