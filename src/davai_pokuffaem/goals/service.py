"""A goal for the year: so many new dishes.

New is a recipe the person has never marked as cooked before, on any day of any year; a post with
a recipe marks it as well. Others see how many there are of how many; whether one keeps up with
the plan is seen by the person alone.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core import notifications
from davai_pokuffaem.core.clock import ZONE
from davai_pokuffaem.core.storage import Storage
from davai_pokuffaem.goals.models import YearGoal
from davai_pokuffaem.people import service as people
from davai_pokuffaem.people.models import ACTIVE, Follow

# From this day the goal is set for the next year.
OPENS = (12, 20)
MOST = 1000
FRIENDS = 50
LATEST = 12
PAGE = "/my/goal"

# The first time each recipe was cooked, whichever way it was told.
_FIRST = """
SELECT e.user_id, e.recipe_id, min(e.at) AS at FROM (
    SELECT user_id, recipe_id, cooked_at AS at FROM cooked WHERE user_id = ANY(:people)
    UNION ALL
    SELECT p.author_id, pr.recipe_id, p.created_at
      FROM post p JOIN post_recipe pr ON pr.post_id = p.id
     WHERE p.author_id = ANY(:people) AND NOT p.hidden
) e GROUP BY e.user_id, e.recipe_id"""
_COUNT = text(
    "SELECT user_id, extract(year FROM at AT TIME ZONE 'Europe/Moscow')::int AS year,"  # noqa: S608
    " count(*)"
    f" FROM ({_FIRST}) f GROUP BY 1, 2"
)
_LATEST = text(
    "SELECT r.slug, v.title, r.hidden OR r.visibility <> 'public' AS closed"  # noqa: S608
    f" FROM ({_FIRST}) f JOIN recipe r ON r.id = f.recipe_id"
    " JOIN recipe_revision v ON v.id = r.published_revision_id"
    " WHERE extract(year FROM f.at AT TIME ZONE 'Europe/Moscow') = :year"
    " ORDER BY f.at DESC, r.id DESC LIMIT :limit"
)


class GoalError(Exception):
    """What is wrong with the number, in words for the person."""


def today() -> date:
    return datetime.now(ZONE).date()


def year_to_set(on: date | None = None) -> int:
    on = on or today()
    return on.year + 1 if (on.month, on.day) >= OPENS else on.year


@dataclass
class Shown:
    """A goal with what there is of it."""

    year: int
    target: int
    count: int
    done: bool
    # The year has not begun, or is over.
    ahead: bool
    over: bool


@dataclass
class Mine(Shown):
    hidden: bool
    # Dishes more (or less, below zero) than the plan asks for by today; for the owner alone.
    lead: int


def planned(goal: YearGoal, on: date) -> int:
    """How many dishes there should be by the morning of this day, going evenly."""
    end = date(goal.year + 1, 1, 1)
    if on <= goal.since:
        return min(goal.base, goal.target)
    if on >= end or goal.base >= goal.target:
        return goal.target
    whole, gone = (end - goal.since).days, (on - goal.since).days
    return goal.base + (goal.target - goal.base) * gone // whole


async def counts(db: AsyncSession, ids: Sequence[int]) -> dict[tuple[int, int], int]:
    """New dishes of these people: (person, year) -> how many."""
    if not ids:
        return {}
    rows = await db.execute(_COUNT, {"people": list(ids)})
    return {(person, year): count for person, year, count in rows}


def _shown(goal: YearGoal, count: int, on: date) -> Shown:
    return Shown(
        goal.year,
        goal.target,
        count,
        count >= goal.target,
        goal.year > on.year,
        goal.year < on.year,
    )


def _mine(goal: YearGoal, count: int, on: date) -> Mine:
    seen = _shown(goal, count, on)
    return Mine(**vars(seen), hidden=goal.hidden, lead=count - planned(goal, on))


async def mine(db: AsyncSession, user_id: int) -> list[Mine]:
    """The goals of the years that are not over, the nearest first."""
    on = today()
    goals = (
        await db.scalars(
            select(YearGoal)
            .where(YearGoal.user_id == user_id, YearGoal.year >= on.year)
            .order_by(YearGoal.year)
        )
    ).all()
    known = await counts(db, [user_id]) if goals else {}
    return [_mine(goal, known.get((user_id, goal.year), 0), on) for goal in goals]


async def of_person(db: AsyncSession, person_id: int) -> tuple[Shown | None, list[Shown]]:
    """For others: the goal of this year and the goals reached, the last first."""
    on = today()
    goals = (
        await db.scalars(
            select(YearGoal)
            .where(
                YearGoal.user_id == person_id, YearGoal.year <= on.year, YearGoal.hidden.is_(False)
            )
            .order_by(YearGoal.year.desc())
        )
    ).all()
    if not goals:
        return None, []
    known = await counts(db, [person_id])
    shown = [_shown(goal, known.get((person_id, goal.year), 0), on) for goal in goals]
    return next((s for s in shown if not s.over), None), [s for s in shown if s.done]


async def reached(db: AsyncSession, user_id: int) -> list[Shown]:
    """One's own goals reached, the hidden ones too."""
    on = today()
    goals = (
        await db.scalars(
            select(YearGoal)
            .where(YearGoal.user_id == user_id, YearGoal.year <= on.year)
            .order_by(YearGoal.year.desc())
        )
    ).all()
    known = await counts(db, [user_id]) if goals else {}
    shown = [_shown(goal, known.get((user_id, goal.year), 0), on) for goal in goals]
    return [s for s in shown if s.done]


async def of_year(db: AsyncSession, user_id: int, year: int, *, own: bool) -> Shown | None:
    """For the story of a year; by a link a hidden goal is not told."""
    goal = await db.get(YearGoal, (user_id, year))
    if goal is None or (goal.hidden and not own):
        return None
    return _shown(goal, (await counts(db, [user_id])).get((user_id, year), 0), today())


@dataclass
class Friend:
    face: people.Face
    target: int
    count: int


async def friends(db: AsyncSession, storage: Storage, user_id: int, year: int) -> list[Friend]:
    """People one follows with a goal for the year that is not hidden, the nearest to it first."""
    rows = (
        await db.execute(
            select(User, YearGoal.target)
            .join(YearGoal, YearGoal.user_id == User.id)
            .join(Follow, Follow.followee_id == User.id)
            .where(
                Follow.follower_id == user_id,
                Follow.status == ACTIVE,
                YearGoal.year == year,
                YearGoal.hidden.is_(False),
                User.hidden.is_(False),
            )
        )
    ).all()
    known = await counts(db, [person.id for person, _ in rows])
    found = [
        Friend(people.face(person, storage), target, known.get((person.id, year), 0))
        for person, target in rows
    ]
    return sorted(found, key=lambda f: (-f.count / f.target, -f.count, f.face.handle))[:FRIENDS]


@dataclass
class Dish:
    title: str
    # Empty when others may not open the recipe any more.
    slug: str


async def latest(db: AsyncSession, user_id: int, year: int) -> list[Dish]:
    rows = await db.execute(_LATEST, {"people": [user_id], "year": year, "limit": LATEST})
    return [Dish(title, "" if closed else slug or "") for slug, title, closed in rows]


async def put(db: AsyncSession, user_id: int, number: str, *, hidden: bool) -> None:
    """Set the goal or change it. A new number starts a new plan from today."""
    number = number.strip()
    if not (number.isascii() and number.isdecimal() and 1 <= int(number[:6]) <= MOST):
        raise GoalError(f"Напишите целое число от 1 до {MOST}.")
    target, year, on = int(number), year_to_set(), today()
    former = await db.get(YearGoal, (user_id, year))
    if former is not None and former.target == target:
        former.hidden = hidden
        await db.commit()
        return
    base = (await counts(db, [user_id])).get((user_id, year), 0)
    values = {
        "target": target,
        "since": max(on, date(year, 1, 1)),
        "base": base,
        "hidden": hidden,
        # What is behind already is no news.
        "told_half": base * 2 >= target,
        "told_done": base >= target,
    }
    await db.execute(
        insert(YearGoal)
        .values(user_id=user_id, year=year, **values)
        .on_conflict_do_update(index_elements=["user_id", "year"], set_=values)
    )
    await db.commit()


async def drop(db: AsyncSession, user_id: int) -> None:
    await db.execute(
        delete(YearGoal).where(YearGoal.user_id == user_id, YearGoal.year == year_to_set())
    )
    await db.commit()


async def _tell(db: AsyncSession, goals: Sequence[YearGoal]) -> None:
    known = await counts(db, sorted({goal.user_id for goal in goals}))
    for goal in goals:
        count = known.get((goal.user_id, goal.year), 0)
        if count >= goal.target:
            goal.told_half = goal.told_done = True
            notifications.add(
                db,
                goal.user_id,
                f"Кулинарная цель {goal.year} достигнута! Новых блюд: {count}. Значок в профиле.",
                PAGE,
            )
        elif count * 2 >= goal.target and not goal.told_half:
            goal.told_half = True
            notifications.add(
                db,
                goal.user_id,
                f"Половина кулинарной цели {goal.year} позади: {count} из {goal.target}.",
                PAGE,
            )


def _waiting(year: int):  # type: ignore[no-untyped-def]
    return (
        select(YearGoal)
        .where(YearGoal.year == year, YearGoal.told_done.is_(False))
        .order_by(YearGoal.user_id)
        # The worker and a press of the button at once must not tell twice.
        .with_for_update(skip_locked=True)
    )


async def refresh(db: AsyncSession, user_id: int) -> None:
    """After a dish was cooked, in the caller's transaction."""
    await _tell(
        db, (await db.scalars(_waiting(today().year).where(YearGoal.user_id == user_id))).all()
    )


async def tell_all(db: AsyncSession) -> None:
    """The work of the worker: what came with posts and whatever was missed."""
    await _tell(db, (await db.scalars(_waiting(today().year))).all())
    await db.commit()


async def exported(db: AsyncSession, user_id: int) -> list[dict[str, object]]:
    goals = await db.scalars(
        select(YearGoal).where(YearGoal.user_id == user_id).order_by(YearGoal.year)
    )
    known = await counts(db, [user_id])
    return [
        {"year": g.year, "target": g.target, "cooked": known.get((user_id, g.year), 0)}
        for g in goals
    ]
