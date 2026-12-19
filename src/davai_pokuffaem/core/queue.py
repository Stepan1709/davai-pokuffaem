"""Background jobs stored in PostgreSQL next to the data they belong to."""

import logging
import traceback
from collections.abc import Awaitable, Callable, Mapping
from datetime import datetime, timedelta

from sqlalchemy import (
    DateTime,
    Executable,
    Index,
    String,
    and_,
    delete,
    func,
    or_,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.core.db import Base

MAX_ATTEMPTS = 8
# Doubles after every failure: about an hour of retries in total.
FIRST_RETRY = timedelta(seconds=30)
# A job still "running" after this belongs to a dead worker.
LEASE = timedelta(minutes=1)
UNFINISHED = text("status IN ('pending', 'running')")

logger = logging.getLogger(__name__)

Handler = Callable[[dict[str, object]], Awaitable[None]]


class Postpone(Exception):  # noqa: N818 - not a failure
    """The job cannot run yet: try again later, without counting an attempt."""

    def __init__(self, delay: timedelta) -> None:
        super().__init__(delay)
        self.delay = delay


class Job(Base):
    __tablename__ = "job"
    __table_args__ = (
        Index("uq_job_dedup_key_unfinished", "dedup_key", unique=True, postgresql_where=UNFINISHED),
        Index("ix_job_status_run_at", "status", "run_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(64))
    # Ids only: no addresses, tokens or other personal data.
    payload: Mapped[dict[str, object]] = mapped_column(JSONB)
    dedup_key: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(16), server_default="pending")
    attempts: Mapped[int] = mapped_column(server_default="0")
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


async def enqueue(
    db: AsyncSession, kind: str, payload: dict[str, object], dedup_key: str | None = None
) -> None:
    """Add a job to the caller's transaction; the caller commits."""
    statement = insert(Job).values(kind=kind, payload=payload, dedup_key=dedup_key)
    await db.execute(
        statement.on_conflict_do_nothing(index_elements=["dedup_key"], index_where=UNFINISHED)
    )


async def _claim(sessions: async_sessionmaker[AsyncSession]) -> Job | None:
    due = or_(
        and_(Job.status == "pending", Job.run_at <= func.now()),
        and_(Job.status == "running", Job.locked_until < func.now()),
    )
    oldest = select(Job).where(due).order_by(Job.run_at, Job.id).limit(1)
    async with sessions() as db:
        while job := await db.scalar(oldest.with_for_update(skip_locked=True)):
            if job.attempts < MAX_ATTEMPTS:
                job.status = "running"
                job.attempts += 1
                job.locked_until = func.now() + LEASE
                await db.commit()
                await db.refresh(job)
                return job
            job.status = "failed"
            await db.commit()
    return None


async def run_once(
    sessions: async_sessionmaker[AsyncSession], handlers: Mapping[str, Handler]
) -> bool:
    """Run one due job. Return False when there is nothing to do."""
    job = await _claim(sessions)
    if job is None:
        return False
    # Another worker may have taken the job over if we were too slow.
    ours = and_(Job.id == job.id, Job.attempts == job.attempts)
    finish: Executable
    try:
        await handlers[job.kind](job.payload)
    except Postpone as later:
        finish = (
            update(Job)
            .where(ours)
            .values(status="pending", run_at=func.now() + later.delay, attempts=Job.attempts - 1)
        )
    except Exception as error:
        # Only the type and the frames: messages may carry addresses or other personal data.
        logger.error(
            "job %s (%s) failed: %s\n%s",
            job.id,
            job.kind,
            type(error).__name__,
            "".join(traceback.format_tb(error.__traceback__)),
        )
        finish = (
            update(Job)
            .where(ours)
            .values(
                status="failed" if job.attempts >= MAX_ATTEMPTS else "pending",
                run_at=func.now() + FIRST_RETRY * 2 ** (job.attempts - 1),
                last_error=type(error).__name__,
            )
        )
    else:
        finish = delete(Job).where(ours)
    async with sessions() as db:
        await db.execute(finish)
        await db.commit()
    return True
