"""Background worker. Run with `python -m davai_pokuffaem.worker`."""

import asyncio
import logging
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from davai_pokuffaem.accounts import emails
from davai_pokuffaem.collections import jobs as collection_jobs
from davai_pokuffaem.content import drafts
from davai_pokuffaem.core import queue
from davai_pokuffaem.core.clock import ZONE
from davai_pokuffaem.core.logs import configure_logging
from davai_pokuffaem.moderation import jobs as moderation_jobs
from davai_pokuffaem.recipes import jobs as recipe_jobs
from davai_pokuffaem.settings import Settings

IDLE_SECONDS = 1.0

logger = logging.getLogger("davai_pokuffaem.worker")


def handlers(
    settings: Settings, sessions: async_sessionmaker[AsyncSession]
) -> dict[str, queue.Handler]:
    return (
        emails.handlers(settings, sessions)
        | moderation_jobs.handlers(settings, sessions)
        | collection_jobs.handlers(settings, sessions)
        | recipe_jobs.handlers(settings, sessions)
        | drafts.handlers(settings, sessions)
    )


def _period() -> str:
    """Periodic jobs are added once an hour, so that new recipes fill empty places."""
    return datetime.now(ZONE).strftime("%Y-%m-%dT%H")


async def schedule(sessions: async_sessionmaker[AsyncSession]) -> None:
    await collection_jobs.enqueue(sessions, _period())


async def run(settings: Settings) -> None:
    engine = create_async_engine(
        settings.database_url.get_secret_value(), pool_pre_ping=True, hide_parameters=True
    )
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    registered = handlers(settings, sessions)
    logger.info("worker started")
    scheduled = ""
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
        if not busy:
            await asyncio.sleep(IDLE_SECONDS)


if __name__ == "__main__":
    configure_logging()
    asyncio.run(run(Settings()))
