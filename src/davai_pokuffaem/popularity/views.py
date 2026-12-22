"""Views: one person counts once a day, an author's own views do not count.

A view is first marked in Redis; the worker moves what has gathered into the database, so a
page view costs no write to it.
"""

import logging

from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

DAY = 24 * 60 * 60
PENDING = "views:pending"
FLUSHING = "views:flushing"
KINDS = ("recipe", "post")

logger = logging.getLogger(__name__)


async def record(redis: Redis, kind: str, target_id: int, viewer: str) -> bool:
    """Count a view unless this viewer was counted within a day. True when it counted."""
    if kind not in KINDS:
        raise ValueError(kind)
    first = await redis.set(f"view:{kind}:{target_id}:{viewer}", 1, nx=True, ex=DAY)
    if not first:
        return False
    await redis.hincrby(PENDING, f"{kind}:{target_id}", 1)
    return True


_ADD = {
    kind: text(f"UPDATE {kind} SET view_count = view_count + :n WHERE id = :id")  # noqa: S608 (fixed names)
    for kind in KINDS
}
_HOUR = text(
    "INSERT INTO view_hour (target_type, target_id, hour, views)"
    " VALUES (:kind, :id, date_trunc('hour', now()), :n)"
    " ON CONFLICT (target_type, target_id, hour) DO UPDATE SET views = view_hour.views + :n"
)


async def flush(redis: Redis, db: AsyncSession) -> int:
    """Move gathered views into the database. Returns how many targets got views."""
    if not await redis.exists(PENDING) and not await redis.exists(FLUSHING):
        return 0
    # A batch left by a failed run goes first; a new one is taken only after it.
    if not await redis.exists(FLUSHING):
        await redis.rename(PENDING, FLUSHING)
    gathered = await redis.hgetall(FLUSHING)
    for field, value in gathered.items():
        kind, _, raw_id = (field.decode() if isinstance(field, bytes) else field).partition(":")
        if kind not in KINDS or not raw_id.isdigit():
            continue
        params = {"kind": kind, "id": int(raw_id), "n": int(value)}
        await db.execute(_ADD[kind], params)
        await db.execute(_HOUR, params)
    await db.commit()
    await redis.delete(FLUSHING)
    return len(gathered)
