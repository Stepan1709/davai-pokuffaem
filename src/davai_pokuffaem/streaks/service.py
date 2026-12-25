"""Weeks with cooking, seen by everyone, and days on the site, for oneself.

What is stored of the weeks goes up to the last one counted; anyone who looks counts on from
there, and the worker writes it down. The past counts too: a streak begins with the first dish.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy import or_, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core import notifications
from davai_pokuffaem.core.clock import ZONE
from davai_pokuffaem.streaks import weeks
from davai_pokuffaem.streaks.models import CookingStreak, VisitStreak
from davai_pokuffaem.streaks.weeks import WEEK, State

# A missed day is forgiven when the one before it was at least this long ago.
FORGIVE_EVERY = timedelta(days=7)


class StreakError(Exception):
    """Says to the person why it was not done."""


def now() -> datetime:
    return datetime.now(ZONE)


# --- weeks with cooking


@dataclass
class Cooking:
    length: int
    best: int
    # The highest number of weeks that has brought a badge.
    badge: int | None
    # Something is cooked this week.
    done: bool
    # For the owner alone.
    frozen: str = ""
    can_freeze: bool = False
    can_freeze_next: bool = False
    freeze_from: date | None = None


_FIRST = text(f"SELECT min(week) FROM ({weeks.COOKED}) c WHERE user_id = :person")  # noqa: S608
_BEGIN = text(
    "INSERT INTO cooking_streak (user_id, counted_week)"  # noqa: S608 (only constants)
    f" SELECT user_id, min(week) - 7 FROM ({weeks.COOKED}) c GROUP BY user_id"
    " ON CONFLICT DO NOTHING"
)


async def _state(db: AsyncSession, user_id: int, this_week: date) -> tuple[State, bool] | None:
    """The streak now and whether this week is done; nothing for who has never cooked."""
    row = await db.get(CookingStreak, user_id)
    if row is None:
        first = await db.scalar(_FIRST, {"person": user_id})
        if first is None:
            return None
        state = State(0, 0, first - WEEK, None)
    else:
        state = State(row.length, row.best, row.counted_week, row.frozen_week)
    done = await weeks.done_since(db, [user_id], state.counted_week)
    weeks.advance(state, lambda week: (user_id, week) in done, this_week)
    return state, (user_id, this_week) in done


async def cooking(db: AsyncSession, user_id: int, *, own: bool) -> Cooking | None:
    this_week = weeks.monday(now())
    found = await _state(db, user_id, this_week)
    if found is None:
        return None
    state, done = found
    length = state.length + done
    best = max(state.best, length)
    shown = Cooking(length, best, weeks.badge_for(best), done)
    if own:
        shown.frozen = weeks.which_frozen(state, this_week)
        shown.can_freeze = bool(length) and not done and weeks.may_freeze(state, this_week)
        shown.can_freeze_next = bool(length) and weeks.may_freeze(state, this_week + WEEK)
        shown.freeze_from = weeks.freeze_from(state, this_week)
    return shown


async def freeze(db: AsyncSession, user_id: int, which: str) -> None:
    """Let this week or the next one off, or take that back while the week is not over."""
    this_week = weeks.monday(now())
    await db.execute(select(User.id).where(User.id == user_id).with_for_update())
    found = await _state(db, user_id, this_week)
    if found is None or not found[0].length + found[1]:
        raise StreakError("Замораживать пока нечего: приготовьте что-нибудь, и серия начнётся.")
    state = found[0]
    if which == "off":
        if weeks.which_frozen(state, this_week):
            state.frozen_week = None
    else:
        week = this_week + WEEK if which == "next" else this_week
        if not weeks.may_freeze(state, week):
            raise StreakError("Заморозить серию можно раз в 12 недель.")
        state.frozen_week = week
    values = {
        "length": state.length,
        "best": state.best,
        "counted_week": state.counted_week,
        "frozen_week": state.frozen_week,
    }
    await db.execute(
        insert(CookingStreak)
        .values(user_id=user_id, **values)
        .on_conflict_do_update(index_elements=["user_id"], set_=values)
    )


async def tick(db: AsyncSession) -> None:
    """The work of the worker: begin, count the weeks that are over, tell of badges."""
    this_week = weeks.monday(now())
    await db.execute(_BEGIN)
    cooks = text(f"user_id IN (SELECT user_id FROM ({weeks.COOKED}) c WHERE at >= :week)")  # noqa: S608
    rows = (
        await db.scalars(
            select(CookingStreak)
            .where(
                or_(
                    CookingStreak.counted_week < this_week - WEEK,
                    cooks.bindparams(week=weeks.start_of(this_week)),
                )
            )
            .with_for_update()
        )
    ).all()
    if rows:
        done = await weeks.done_since(
            db, [row.user_id for row in rows], min(row.counted_week for row in rows)
        )
        for row in rows:
            await _write(db, row, done, this_week)
    await db.commit()


async def _write(db: AsyncSession, row: CookingStreak, done: weeks.Done, this_week: date) -> None:
    person = row.user_id
    state = weeks.advance(
        State(row.length, row.best, row.counted_week, row.frozen_week),
        lambda week: (person, week) in done,
        this_week,
    )
    row.length, row.counted_week = state.length, state.counted_week
    row.frozen_week = state.frozen_week
    row.best = max(state.best, state.length + ((person, this_week) in done))
    badge = weeks.badge_for(row.best) or 0
    if badge > row.told:
        row.told = badge
        handle = await db.scalar(select(User.handle).where(User.id == person))
        notifications.add(
            db,
            person,
            f"Вы готовите {weeks.in_weeks(badge)} подряд! Значок уже в профиле.",
            f"/u/{handle}",
        )


# --- days on the site


@dataclass
class Visits:
    length: int
    best: int


async def visited(redis: Redis, db: AsyncSession, user_id: int) -> None:
    """Note that the person is here today. Redis remembers it, so the database is asked once."""
    today = now().astimezone(ZONE).date()
    key = f"visited:{user_id}:{today}"
    if await redis.exists(key):
        return
    await db.execute(
        insert(VisitStreak).values(user_id=user_id, last_day=today).on_conflict_do_nothing()
    )
    row = await db.scalar(
        select(VisitStreak).where(VisitStreak.user_id == user_id).with_for_update()
    )
    if row is not None and row.last_day < today:
        missed = today - timedelta(days=1)
        away = (today - row.last_day).days
        forgiven = away == 2 and (row.forgiven is None or missed - row.forgiven >= FORGIVE_EVERY)
        if forgiven:
            row.forgiven = missed
        row.length = row.length + 1 if away == 1 or forgiven else 1
        row.best = max(row.best, row.length)
        row.last_day = today
    await db.commit()
    await redis.set(key, 1, ex=2 * 24 * 60 * 60)


async def visits(db: AsyncSession, user_id: int) -> Visits | None:
    row = await db.get(VisitStreak, user_id)
    return Visits(row.length, row.best) if row else None


async def exported(db: AsyncSession, user_id: int) -> dict[str, object]:
    cooked = await cooking(db, user_id, own=False)
    here = await visits(db, user_id)
    return {
        "weeks_with_cooking": {"length": cooked.length, "best": cooked.best} if cooked else None,
        "days_on_the_site": {"length": here.length, "best": here.best} if here else None,
    }
