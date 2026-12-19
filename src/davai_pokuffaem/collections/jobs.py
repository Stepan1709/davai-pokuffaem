"""The background job that keeps a week of sets assembled."""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from davai_pokuffaem.collections import build
from davai_pokuffaem.core import queue
from davai_pokuffaem.settings import Settings

KIND = "collections"


def handlers(
    settings: Settings, sessions: async_sessionmaker[AsyncSession]
) -> dict[str, queue.Handler]:
    async def assemble(payload: dict[str, object]) -> None:
        async with sessions() as db:
            await build.week(db, build.today())

    return {KIND: assemble}


async def enqueue(sessions: async_sessionmaker[AsyncSession], key: str) -> None:
    async with sessions() as db:
        await queue.enqueue(db, KIND, {}, f"{KIND}:{key}")
        await db.commit()
