"""The worker's part of moderation."""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from davai_pokuffaem.ai import providers
from davai_pokuffaem.core import queue
from davai_pokuffaem.moderation import service
from davai_pokuffaem.settings import Settings


def handlers(
    settings: Settings, sessions: async_sessionmaker[AsyncSession]
) -> dict[str, queue.Handler]:
    ai = providers.build(settings.ai_provider)

    async def moderate(payload: dict[str, object]) -> None:
        revision_id = payload["revision_id"]
        assert isinstance(revision_id, int)  # noqa: S101 - we put it there
        await service.judge(sessions, ai, revision_id)

    return {service.KIND: moderate}
