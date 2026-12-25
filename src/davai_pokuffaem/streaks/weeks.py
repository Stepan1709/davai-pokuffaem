"""How weeks in a row are counted, for one person and for two.

A week goes from Monday to Sunday by the time of the site and is named by its Monday.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.core.clock import ZONE

# The weeks in a row that bring a badge.
ROUND = (4, 12, 26, 52)
WEEK = timedelta(weeks=1)
FREEZE_EVERY = timedelta(weeks=12)

# Who cooked in which week.
Done = set[tuple[int, date]]

# A mark «Я приготовил» or a post with a recipe.
COOKED = """
SELECT user_id, date_trunc('week', at AT TIME ZONE 'Europe/Moscow')::date AS week, at
  FROM (SELECT user_id, cooked_at AS at FROM cooked
        UNION ALL
        SELECT p.author_id, p.created_at FROM post p
         WHERE NOT p.hidden AND EXISTS (SELECT 1 FROM post_recipe pr WHERE pr.post_id = p.id)) e"""
_DONE = text(
    f"SELECT DISTINCT user_id, week FROM ({COOKED}) c"  # noqa: S608 (only constants)
    " WHERE user_id = ANY(:people) AND at >= :since"
)


def monday(at: datetime) -> date:
    day = at.astimezone(ZONE).date()
    return day - timedelta(days=day.weekday())


def start_of(day: date) -> datetime:
    return datetime.combine(day, time(), ZONE)


async def done_since(db: AsyncSession, people: Iterable[int], since: date) -> Done:
    rows = await db.execute(_DONE, {"people": list(people), "since": start_of(since)})
    return {(row.user_id, row.week) for row in rows}


def in_weeks(count: int) -> str:
    """«1 неделя», «3 недели», «12 недель»."""
    tens, last = count % 100, count % 10
    if last == 1 and tens != 11:
        return f"{count} неделя"
    few = last in (2, 3, 4) and tens not in (12, 13, 14)
    return f"{count} {'недели' if few else 'недель'}"


@dataclass
class State:
    """A streak up to and with counted_week; the week that goes on is not in it yet."""

    length: int
    best: int
    counted_week: date
    # The last week that was let off, or the next one that will be.
    frozen_week: date | None
    # How long it was when it went out, if it did.
    lost: int = 0


def advance(state: State, is_done: Callable[[date], bool], this_week: date) -> State:
    """Count every week that is over by now."""
    while state.counted_week + WEEK < this_week:
        week = state.counted_week = state.counted_week + WEEK
        if is_done(week):
            state.length += 1
            state.best = max(state.best, state.length)
            if state.frozen_week == week:
                # It was not needed, so it is not spent.
                state.frozen_week = None
        elif state.frozen_week != week:
            state.lost = state.length or state.lost
            state.length = 0
    return state


def may_freeze(state: State, week: date) -> bool:
    return state.frozen_week is None or week >= state.frozen_week + FREEZE_EVERY


def which_frozen(state: State, this_week: date) -> str:
    """ "this", "next" or nothing."""
    names = {this_week: "this", this_week + WEEK: "next"}
    return names.get(state.frozen_week, "") if state.frozen_week else ""


def freeze_from(state: State, this_week: date) -> date | None:
    """The Monday from which it can be frozen again; nothing when it never was, or is now."""
    if state.frozen_week is None or which_frozen(state, this_week):
        return None
    return state.frozen_week + FREEZE_EVERY


def badge_for(best: int) -> int | None:
    return max((weeks for weeks in ROUND if weeks <= best), default=None)
