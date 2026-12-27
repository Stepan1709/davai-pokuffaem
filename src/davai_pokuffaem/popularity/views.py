"""Views: one person counts once a day, an author's own views do not count.

A view is first marked in Redis; the worker moves what has gathered into the database, so a
page view costs no write to it.
"""

import logging
from datetime import timedelta

from fastapi import Request
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.core.clock import ZONE
from davai_pokuffaem.core.sessions import anonymous

DAY = 24 * 60 * 60
PENDING = "views:pending"
FLUSHING = "views:flushing"
KINDS = ("recipe", "post")
# The site's zone as an interval; Postgres reads a name like "+03:00" as west of Greenwich.
ZONE_INTERVAL = ZONE.utcoffset(None) or timedelta()

logger = logging.getLogger(__name__)


async def viewer_of(request: Request, user_id: int | None) -> str:
    """Whose view it is. Guests are told apart by address: a session of theirs is easy to renew."""
    if user_id is not None:
        return f"u{user_id}"
    address = request.client.host if request.client else "unknown"
    return "a" + await anonymous(request.app.state.redis, address)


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
# The author's views of the day, in the site's zone, for their statistics.
_AUTHOR_DAY = {
    kind: text(
        "INSERT INTO author_day (user_id, day, views)"  # noqa: S608 (fixed names)
        " SELECT author_id, (now() AT TIME ZONE CAST(:zone AS interval))::date, :n"
        f" FROM {kind} WHERE id = :id AND author_id IS NOT NULL"
        " ON CONFLICT (user_id, day) DO UPDATE SET views = author_day.views + :n"
    )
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
        await db.execute(_AUTHOR_DAY[kind], params | {"zone": ZONE_INTERVAL})
    await db.commit()
    await redis.delete(FLUSHING)
    return len(gathered)
