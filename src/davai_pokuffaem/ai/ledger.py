"""The journal of model calls and the daily spending limit."""

from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import DateTime, Numeric, String, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.ai.interface import Reply, Usage
from davai_pokuffaem.core import queue, site_settings
from davai_pokuffaem.core.clock import ZONE
from davai_pokuffaem.core.db import Base

# How long a call waits when the money of the day is spent.
WAIT = timedelta(hours=1)


class AiCall(Base):
    __tablename__ = "ai_call"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(16))
    model: Mapped[str] = mapped_column(String(64))
    prompt_version: Mapped[str] = mapped_column(String(32))
    tokens_in: Mapped[int]
    tokens_out: Mapped[int]
    cost_rub: Mapped[Decimal] = mapped_column(Numeric(10, 4))
    # ok, or the name of the error.
    result: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


async def _spent_today(db: AsyncSession) -> Decimal:
    midnight = datetime.now(ZONE).replace(hour=0, minute=0, second=0, microsecond=0)
    total = await db.scalar(
        select(func.coalesce(func.sum(AiCall.cost_rub), 0)).where(AiCall.created_at >= midnight)
    )
    return Decimal(total or 0)


async def call[T](
    sessions: async_sessionmaker[AsyncSession],
    kind: str,
    model: str,
    ask: Callable[[], Awaitable[Reply[T]]],
) -> T:
    """Ask the model and write the call down. Over the limit the job is put off."""
    async with sessions() as db:
        limit = await site_settings.get_number(db, site_settings.AI_DAILY_LIMIT)
        if await _spent_today(db) >= limit:
            raise queue.Postpone(WAIT)
    usage = Usage("", 0, 0, Decimal(0))
    result = "ok"
    try:
        reply = await ask()
        usage = reply.usage
    except Exception as error:
        result = type(error).__name__[:64]
        raise
    finally:
        async with sessions() as db:
            db.add(
                AiCall(
                    kind=kind,
                    model=model,
                    prompt_version=usage.prompt_version,
                    tokens_in=usage.tokens_in,
                    tokens_out=usage.tokens_out,
                    cost_rub=usage.cost_rub,
                    result=result,
                )
            )
            await db.commit()
    return reply.answer
