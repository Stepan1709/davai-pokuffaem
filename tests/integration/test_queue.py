import asyncio
from collections.abc import Awaitable, Callable

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from davai_pokuffaem.core import queue
from davai_pokuffaem.settings import Settings

from .conftest import Database

pytestmark = pytest.mark.integration

Sessions = async_sessionmaker[AsyncSession]


def run(settings: Settings, scenario: Callable[[Sessions], Awaitable[None]]) -> None:
    async def main() -> None:
        engine = create_async_engine(settings.database_url.get_secret_value())
        try:
            await scenario(async_sessionmaker(engine, expire_on_commit=False))
        finally:
            await engine.dispose()

    asyncio.run(main())


async def put(sessions: Sessions, kind: str = "work", dedup_key: str | None = None) -> None:
    async with sessions() as db:
        await queue.enqueue(db, kind, {"n": 1}, dedup_key=dedup_key)
        await db.commit()


def rows(database: Database) -> list[dict[str, object]]:
    return [dict(row) for row in database.fetch("SELECT * FROM job ORDER BY id")]


def make_due(database: Database) -> None:
    database.fetch("UPDATE job SET run_at = now(), locked_until = now() - interval '1 second'")


class Recorder:
    def __init__(self, error: Exception | None = None) -> None:
        self.payloads: list[dict[str, object]] = []
        self.error = error

    async def __call__(self, payload: dict[str, object]) -> None:
        self.payloads.append(payload)
        if self.error:
            raise self.error


def test_job_appears_only_with_the_callers_transaction(
    settings: Settings, database: Database
) -> None:
    async def scenario(sessions: Sessions) -> None:
        async with sessions() as db:
            await queue.enqueue(db, "work", {})
            await db.rollback()

    run(settings, scenario)

    assert rows(database) == []


def test_finished_job_is_removed(settings: Settings, database: Database) -> None:
    handler = Recorder()

    async def scenario(sessions: Sessions) -> None:
        await put(sessions)
        assert await queue.run_once(sessions, {"work": handler})
        assert not await queue.run_once(sessions, {"work": handler})

    run(settings, scenario)

    assert handler.payloads == [{"n": 1}]
    assert rows(database) == []


def test_failed_job_waits_and_is_retried_until_the_limit(
    settings: Settings, database: Database
) -> None:
    handler = Recorder(RuntimeError("secret@example.com refused"))

    async def scenario(sessions: Sessions) -> None:
        await put(sessions)
        assert await queue.run_once(sessions, {"work": handler})
        assert not await queue.run_once(sessions, {"work": handler}), "retry must wait"
        for _ in range(queue.MAX_ATTEMPTS - 1):
            make_due(database)
            assert await queue.run_once(sessions, {"work": handler})
        make_due(database)
        assert not await queue.run_once(sessions, {"work": handler})

    run(settings, scenario)

    [job] = rows(database)
    assert (job["status"], job["attempts"]) == ("failed", queue.MAX_ATTEMPTS)
    assert job["last_error"] == "RuntimeError", "messages may carry personal data"


def test_job_of_a_dead_worker_is_taken_over_after_the_lease(
    settings: Settings, database: Database
) -> None:
    handler = Recorder()

    async def scenario(sessions: Sessions) -> None:
        await put(sessions)
        database.fetch(
            "UPDATE job SET status = 'running', attempts = 1, "
            "locked_until = now() + interval '1 minute'"
        )
        assert not await queue.run_once(sessions, {"work": handler})
        make_due(database)
        assert await queue.run_once(sessions, {"work": handler})

    run(settings, scenario)

    assert rows(database) == []


def test_job_that_keeps_killing_the_worker_is_given_up(
    settings: Settings, database: Database
) -> None:
    handler = Recorder()

    async def scenario(sessions: Sessions) -> None:
        await put(sessions)
        database.fetch(f"UPDATE job SET status = 'running', attempts = {queue.MAX_ATTEMPTS}")
        make_due(database)
        assert not await queue.run_once(sessions, {"work": handler})

    run(settings, scenario)

    assert handler.payloads == []
    assert rows(database)[0]["status"] == "failed"


def test_two_workers_do_not_take_the_same_job(settings: Settings, database: Database) -> None:
    started: list[object] = []

    async def slow(payload: dict[str, object]) -> None:
        started.append(payload)
        await asyncio.sleep(0.3)

    async def scenario(sessions: Sessions) -> None:
        await put(sessions)
        results = await asyncio.gather(
            queue.run_once(sessions, {"work": slow}), queue.run_once(sessions, {"work": slow})
        )
        assert sorted(results) == [False, True]

    run(settings, scenario)

    assert len(started) == 1


def test_dedup_key_is_unique_among_unfinished_jobs(settings: Settings, database: Database) -> None:
    async def scenario(sessions: Sessions) -> None:
        await put(sessions, dedup_key="a")
        await put(sessions, dedup_key="a")
        assert len(rows(database)) == 1
        await queue.run_once(sessions, {"work": Recorder()})
        await put(sessions, dedup_key="a")
        assert len(rows(database)) == 1

    run(settings, scenario)


def test_unknown_kind_is_a_failed_attempt(settings: Settings, database: Database) -> None:
    async def scenario(sessions: Sessions) -> None:
        await put(sessions, kind="nobody")
        await queue.run_once(sessions, {})

    run(settings, scenario)

    assert rows(database)[0]["attempts"] == 1
