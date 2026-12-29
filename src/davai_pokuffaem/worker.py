"""Background worker. Run with `python -m davai_pokuffaem.worker`."""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from datetime import datetime

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from davai_pokuffaem.accounts import emails
from davai_pokuffaem.awards import service as awards
from davai_pokuffaem.challenges import service as challenges
from davai_pokuffaem.collections import jobs as collection_jobs
from davai_pokuffaem.content import drafts
from davai_pokuffaem.core import queue
from davai_pokuffaem.core.clock import ZONE
from davai_pokuffaem.core.logs import configure_logging
from davai_pokuffaem.feed import service as feed
from davai_pokuffaem.goals import service as goals
from davai_pokuffaem.popularity import trend, views
from davai_pokuffaem.recipes import jobs as recipe_jobs
from davai_pokuffaem.settings import Settings
from davai_pokuffaem.streaks import service as streaks
from davai_pokuffaem.together import service as together

IDLE_SECONDS = 1.0
# Views gathered in Redis go to the database this often; the trend is recounted more rarely.
VIEWS_SECONDS = 60.0
TREND_SECONDS = 300.0
CHALLENGES_SECONDS = 300.0

Count = Callable[[AsyncSession], Awaitable[None]]
COUNTED: Mapping[str, Count] = {
    "challenges": challenges.recount_all,
    "awards": awards.give_all,
    "own streaks": streaks.tick,
    "goals": goals.tell_all,
    "shared streaks": together.tick,
}

logger = logging.getLogger("davai_pokuffaem.worker")


def handlers(
    settings: Settings, sessions: async_sessionmaker[AsyncSession]
) -> dict[str, queue.Handler]:
    return (
        emails.handlers(settings, sessions)
        | collection_jobs.handlers(settings, sessions)
        | recipe_jobs.handlers(settings, sessions)
        | drafts.handlers(settings, sessions)
    )


def _period() -> str:
    """Periodic jobs are added once an hour, so that new recipes fill empty places."""
    return datetime.now(ZONE).strftime("%Y-%m-%dT%H")


async def schedule(sessions: async_sessionmaker[AsyncSession]) -> None:
    await collection_jobs.enqueue(sessions, _period())


class Popularity:
    """Moves views into the database and recounts trends, each on its own clock."""

    def __init__(self, redis: Redis, sessions: async_sessionmaker[AsyncSession]) -> None:
        self.redis, self.sessions = redis, sessions
        self.views_at = self.trend_at = 0.0

    async def tick(self) -> None:
        now = time.monotonic()
        if now - self.views_at >= VIEWS_SECONDS:
            self.views_at = now
            async with self.sessions() as db:
                await views.flush(self.redis, db)
        if now - self.trend_at >= TREND_SECONDS:
            self.trend_at = now
            async with self.sessions() as db:
                await trend.recount(db)
                await feed.forget_old(db)


async def count_all(
    sessions: async_sessionmaker[AsyncSession], counted: Mapping[str, Count]
) -> None:
    """Each by itself: a failure of one does not leave the others uncounted."""
    for name, count in counted.items():
        try:
            async with sessions() as db:
                await count(db)
        except Exception as error:
            logger.error("%s not counted: %s", name, type(error).__name__)


async def run(settings: Settings) -> None:
    engine = create_async_engine(
        settings.database_url.get_secret_value(), pool_pre_ping=True, hide_parameters=True
    )
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    registered = handlers(settings, sessions)
    popularity = Popularity(Redis.from_url(settings.redis_url.get_secret_value()), sessions)
    logger.info("worker started")
    scheduled = ""
    challenges_at = -CHALLENGES_SECONDS
    while True:
        try:
            if scheduled != _period():
                await schedule(sessions)
                scheduled = _period()
            busy = await queue.run_once(sessions, registered)
        except Exception as error:
            # The database may be restarting; keep polling.
            logger.error("queue unavailable: %s", type(error).__name__)
            busy = False
        try:
            await popularity.tick()
        except Exception as error:
            # Views wait in Redis until the next try.
            logger.error("popularity not updated: %s", type(error).__name__)
        if time.monotonic() - challenges_at >= CHALLENGES_SECONDS:
            challenges_at = time.monotonic()
            await count_all(sessions, COUNTED)
        if not busy:
            await asyncio.sleep(IDLE_SECONDS)


if __name__ == "__main__":
    configure_logging()
    asyncio.run(run(Settings()))
