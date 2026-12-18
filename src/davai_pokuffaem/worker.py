"""Background worker. Run with `python -m davai_pokuffaem.worker`."""

import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from davai_pokuffaem.accounts import emails
from davai_pokuffaem.core import queue
from davai_pokuffaem.core.logs import configure_logging
from davai_pokuffaem.moderation import jobs as moderation_jobs
from davai_pokuffaem.settings import Settings

IDLE_SECONDS = 1.0

logger = logging.getLogger("davai_pokuffaem.worker")


def handlers(
    settings: Settings, sessions: async_sessionmaker[AsyncSession]
) -> dict[str, queue.Handler]:
    return emails.handlers(settings, sessions) | moderation_jobs.handlers(settings, sessions)


async def run(settings: Settings) -> None:
    engine = create_async_engine(
        settings.database_url.get_secret_value(), pool_pre_ping=True, hide_parameters=True
    )
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    registered = handlers(settings, sessions)
    logger.info("worker started")
    while True:
        try:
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
