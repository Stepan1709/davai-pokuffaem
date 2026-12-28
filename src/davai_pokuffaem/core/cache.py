"""Public data kept in Redis. Only what a guest may see goes in here.

Every key carries versions that the database raises itself (triggers), so whatever made a
change, old entries are not read again; they expire on their own. A recipe page has its own
version (`recipe.page_version`); the lists have one, and so has the directory both show.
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
LISTS = 1
DIRECTORY = 2
COLLECTIONS = 3

logger = logging.getLogger(__name__)


class CacheVersion(Base):
    """A row per thing that has a version: LISTS, DIRECTORY."""

    __tablename__ = "cache_version"

    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(BigInteger)


async def versions(db: AsyncSession) -> dict[int, int]:
    """Read before the data: what was loaded later is never kept under a newer version."""
    rows = await db.execute(select(CacheVersion.id, CacheVersion.version))
    return {key: value for key, value in rows}


def adapter[T](kind: type[T]) -> TypeAdapter[T]:
    return TypeAdapter(kind)


async def cached[T](
    redis: Redis,
    codec: TypeAdapter[T],
    key: str,
    load: Callable[[], Awaitable[T]],
    ttl: int = TTL_SECONDS,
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
            await redis.set(key, codec.dump_json(value), ex=ttl)
        except RedisError as error:
            logger.warning("cache write failed: %s", type(error).__name__)
    return value
