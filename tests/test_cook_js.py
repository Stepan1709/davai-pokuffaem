"""The timers of the cooking page, run by Node: the part that does not need a browser."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "src/davai_pokuffaem/web/static/cook.js"
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="Node is not installed")


def run(expression: str) -> object:
    code = f"const cook = require({json.dumps(str(SCRIPT))}); "
    code += f"console.log(JSON.stringify({expression}))"
    assert NODE is not None
    done = subprocess.run(  # noqa: S603 - our own script
        [NODE, "-e", code], capture_output=True, text=True, check=True, encoding="utf-8"
    )
    return json.loads(done.stdout)


def test_several_timers_count_from_the_clock_not_from_ticks() -> None:
    state = "cook.start(cook.start(cook.empty(), 0, 10, 1000), 2, 1, 1000)"

    # Half an hour of a locked screen later both are over; before that each has its own rest.
    assert run(f"{state}.timers.map(t => cook.left(t, 31000))") == [570_000, 30_000]
    assert run(f"cook.due({state}, 1801000).map(t => t.step)") == [0, 2]


def test_a_step_keeps_one_timer_and_it_can_be_removed() -> None:
    state = "cook.start(cook.start(cook.empty(), 1, 5, 0), 1, 5, 9000)"

    assert run(f"{state}.timers.length") == 1
    assert run(f"cook.stop({state}, 1).timers") == []


def test_the_state_survives_a_reload_and_bad_data_is_ignored() -> None:
    state = "cook.start(cook.empty(), 1, 5, 0)"

    assert run(f"cook.restore(JSON.stringify({state}))") == run(state)
    for raw in ("null", "'{'", "'[1]'", "'{\"timers\": 5}'"):
        assert run(f"cook.restore({raw})") == run("cook.empty()")


def test_time_is_shown_in_minutes_and_seconds() -> None:
    shown = "[0, 1, 59000, 61000, 3600000].map(cook.clock)"

    assert run(shown) == ["0:00", "0:01", "0:59", "1:01", "60:00"]
