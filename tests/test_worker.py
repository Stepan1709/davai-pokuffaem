import asyncio
from typing import Any

import pytest

from davai_pokuffaem import worker


class Session:
    async def __aenter__(self) -> str:
        return "db"

    async def __aexit__(self, *_: object) -> None:
        return None


def test_a_failed_count_does_not_stop_the_others(caplog: pytest.LogCaptureFixture) -> None:
    done = []

    def count(name: str) -> worker.Count:
        async def run(_: Any) -> None:
            if name == "challenges":
                raise ValueError("a secret")
            done.append(name)

        return run

    names = ("challenges", "awards", "own streaks", "shared streaks")
    assert set(names) <= set(worker.COUNTED)

    asyncio.run(worker.count_all(Session, {name: count(name) for name in names}))  # type: ignore[arg-type]

    assert done == ["awards", "own streaks", "shared streaks"]
    assert caplog.messages == ["challenges not counted: ValueError"]
