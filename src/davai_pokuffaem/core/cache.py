"""Public data kept in Redis. Only what a guest may see goes in here.

Every key carries the version of the public data. The database raises the version itself
(triggers, when the change commits), so whatever changed it, old entries are not read again;
they expire on their own.
"""

import logging
from collections.abc import Awaitable, Callable

from pydantic import TypeAdapter, ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import BigInteger, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.core.db import Base

TTL_SECONDS = 600

logger = logging.getLogger(__name__)


class CacheVersion(Base):
    """One row."""

    __tablename__ = "cache_version"

    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(BigInteger)


async def version(db: AsyncSession) -> int:
    """Read before the data: what was loaded later is never kept under a newer version."""
    return await db.scalar(select(CacheVersion.version).where(CacheVersion.id == 1)) or 0


def adapter[T](kind: type[T]) -> TypeAdapter[T]:
    return TypeAdapter(kind)


async def cached[T](
    redis: Redis, codec: TypeAdapter[T], key: str, load: Callable[[], Awaitable[T]]
) -> T:
    """The stored value, or the loaded one. None is not stored. Without Redis, just load."""
    try:
        raw = await redis.get(key)
        if raw is not None:
            return codec.validate_json(raw)
    except ValidationError:
        # Written by an older version of the code.
        pass
    except RedisError as error:
        logger.warning("cache read failed: %s", type(error).__name__)
    value = await load()
    if value is not None:
        try:
            await redis.set(key, codec.dump_json(value), ex=TTL_SECONDS)
        except RedisError as error:
            logger.warning("cache write failed: %s", type(error).__name__)
    return value
