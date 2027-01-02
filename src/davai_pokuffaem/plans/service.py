"""The plan of a week: dishes on days, shopping for them, and days filled by one's taste.

Only the person sees it. This week and the next one can be changed, from today on; the weeks
before are there to look at and to repeat.
"""

import random
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy import delete, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.catalog import search
from davai_pokuffaem.core.clock import ZONE
from davai_pokuffaem.match import service as match
from davai_pokuffaem.plans.models import PlanDish
from davai_pokuffaem.profiles import service as profiles
from davai_pokuffaem.profiles.models import HealthProfile
from davai_pokuffaem.recipes.favorites import published
from davai_pokuffaem.recipes.models import Recipe, RecipeRevision
from davai_pokuffaem.recipes.service import MAX_SERVINGS
from davai_pokuffaem.shopping import service as shopping
from davai_pokuffaem.shopping.models import ShoppingRecipe
from davai_pokuffaem.streaks.weeks import WEEK

DAY = timedelta(days=1)
# A day holds so many dishes at most; so many weeks back can be looked at.
MAX_DISHES = 8
WEEKS_BACK = 8
# A day is filled with a dish of these kinds, not cooked or planned lately, and not one that
# takes half a day; of the best ones by chance, so that weeks differ.
MAIN = ("lunch", "dinner")
LATELY = timedelta(days=14)
LONGEST = 120
BEST = 12


class PlanError(Exception):
    """What is wrong, in words for the person."""


def today() -> date:
    return datetime.now(ZONE).date()


def this_week() -> date:
    on = today()
    return on - timedelta(days=on.weekday())


def week_of(value: str) -> date:
    """The Monday asked for, or that of this week when there is no such week to show."""
    now = this_week()
    try:
        asked = date.fromisoformat(value)
    except ValueError:
        return now
    asked -= timedelta(days=asked.weekday())
    return asked if now - WEEKS_BACK * WEEK <= asked <= now + WEEK else now


def _open_day(value: str) -> date:
    """A day that can be planned: from today to the end of the next week."""
    try:
        day = date.fromisoformat(value)
    except ValueError:
        raise PlanError("Выберите день.") from None
    if not today() <= day < this_week() + 2 * WEEK:
        raise PlanError("Планировать можно с сегодняшнего дня и до конца следующей недели.")
    return day


def _number(value: str) -> int | None:
    value = value.strip()
    if not value:
        return None
    if not (value.isascii() and value.isdecimal() and 1 <= int(value[:5]) <= MAX_SERVINGS):
        raise PlanError(f"Порций может быть от 1 до {MAX_SERVINGS}.")
    return int(value)


# --- showing


@dataclass
class Planned:
    id: int
    servings: int
    # None when the recipe cannot be opened any more.
    card: search.Card | None
    # Its products are in the shopping list, or were bought.
    listed: bool
    cooked: bool


@dataclass
class Day:
    day: date
    past: bool
    dishes: list[Planned] = field(default_factory=list)
    # A portion of every dish of the day.
    total: dict[str, int] = field(default_factory=dict)


@dataclass
class Week:
    monday: date
    days: list[Day]
    # Dishes from today on whose products are not in the shopping list yet.
    to_buy: int
    # Whether there is anything to repeat, and a day to fill.
    can_copy: bool
    can_fill: bool
    # The goals of a day from the questionnaire, with the consent alone.
    goals: dict[str, int]


_FACTS = ("kcal", "protein", "fat", "carbs")
# On how many days a recipe was cooked: the mark and a post about one dinner are one.
_COOKED = text("""
SELECT recipe_id, count(DISTINCT (at AT TIME ZONE 'Europe/Moscow')::date) FROM (
    SELECT recipe_id, cooked_at AS at FROM cooked WHERE user_id = :user
    UNION ALL
    SELECT pr.recipe_id, p.created_at FROM post p JOIN post_recipe pr ON pr.post_id = p.id
     WHERE p.author_id = :user AND NOT p.hidden
) e WHERE at >= :since AND at < :till GROUP BY recipe_id""")


def _moment(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=ZONE)


async def _cooked(db: AsyncSession, user_id: int, since: date, till: date) -> dict[int, int]:
    days = {"user": user_id, "since": _moment(since), "till": _moment(till)}
    return {recipe_id: count for recipe_id, count in await db.execute(_COOKED, days)}


async def _dishes(db: AsyncSession, user_id: int, since: date, till: date) -> list[PlanDish]:
    found = await db.scalars(
        select(PlanDish)
        .where(PlanDish.user_id == user_id, PlanDish.day >= since, PlanDish.day < till)
        .order_by(PlanDish.day, PlanDish.id)
    )
    return list(found)


async def _cards(
    db: AsyncSession, cache: Redis, user_id: int, recipe_ids: Sequence[int]
) -> dict[int, search.Card]:
    ids = list(dict.fromkeys(recipe_ids))
    cards: list[search.Card] = []
    for start in range(0, len(ids), search.PAGE):
        query = search.Query(recipe_ids=tuple(ids[start : start + search.PAGE]), show_all=True)
        cards += (await search.run(db, query, user_id)).cards
    await match.mark(db, cache, user_id, cards)
    by_slug = {card.slug: card for card in cards}
    rows = await db.execute(select(Recipe.id, Recipe.slug).where(Recipe.id.in_(ids)))
    return {recipe_id: by_slug[slug] for recipe_id, slug in rows if slug in by_slug}


async def goals_of_day(db: AsyncSession, user_id: int) -> dict[str, int]:
    if not await profiles.has_consent(db, user_id):
        return {}
    profile = await db.get(HealthProfile, user_id)
    if profile is None:
        return {}
    return {key: goal for key in _FACTS if (goal := getattr(profile, key))}


async def week(db: AsyncSession, cache: Redis, user_id: int, start: date) -> Week:
    on = today()
    dishes = await _dishes(db, user_id, start, start + WEEK)
    ids = [dish.recipe_id for dish in dishes]
    cards = await _cards(db, cache, user_id, ids) if ids else {}
    cooked = await _cooked(db, user_id, start, start + WEEK) if ids else {}
    facts = {
        row[0]: row[1:]
        for row in await db.execute(
            text(
                "SELECT recipe_id, kcal, protein, fat, carbs FROM recipe_search"
                " WHERE recipe_id = ANY(:ids)"
            ),
            {"ids": ids},
        )
    }
    days = {start + n * DAY: Day(start + n * DAY, start + n * DAY < on) for n in range(7)}
    sums: defaultdict[date, list[float]] = defaultdict(lambda: [0.0] * len(_FACTS))
    for dish in dishes:
        card = cards.get(dish.recipe_id)
        # Planned twice and cooked once: the first of the two is done.
        done = cooked.get(dish.recipe_id, 0) > 0
        if done:
            cooked[dish.recipe_id] -= 1
        days[dish.day].dishes.append(
            Planned(
                dish.id,
                dish.servings,
                card,
                dish.listed == dish.servings,
                done,
            )
        )
        if card is not None and dish.recipe_id in facts:
            for i, value in enumerate(facts[dish.recipe_id]):
                sums[dish.day][i] += float(value)
    for day, values in sums.items():
        days[day].total = {key: round(v) for key, v in zip(_FACTS, values, strict=True)}
    ahead = [day for day in days.values() if not day.past]
    before = await db.scalar(
        select(func.count()).where(
            PlanDish.user_id == user_id,
            PlanDish.day >= max(on, start) - WEEK,
            PlanDish.day < start,
        )
    )
    return Week(
        monday=start,
        days=list(days.values()),
        to_buy=sum(d.card is not None and not d.listed for day in ahead for d in day.dishes),
        can_copy=bool(before) and bool(ahead),
        can_fill=any(not day.dishes for day in ahead),
        goals=await goals_of_day(db, user_id),
    )


@dataclass
class Choice:
    """A day offered in the window on the page of a recipe."""

    day: date
    dishes: int
    has: bool


async def choices(db: AsyncSession, user_id: int, slug: str) -> list[Choice]:
    first, end = today(), this_week() + 2 * WEEK
    rows = await db.execute(
        select(PlanDish.day, Recipe.slug)
        .join(Recipe, Recipe.id == PlanDish.recipe_id)
        .where(PlanDish.user_id == user_id, PlanDish.day >= first, PlanDish.day < end)
    )
    there: defaultdict[date, list[str | None]] = defaultdict(list)
    for day, other in rows:
        there[day].append(other)
    days = [first + n * DAY for n in range((end - first).days)]
    return [Choice(day, len(there[day]), slug in there[day]) for day in days]


# --- changing


async def _lock(db: AsyncSession, user_id: int) -> None:
    """Two presses at the same moment go one after another."""
    await shopping.lock(db, shopping.Whose(user_id))


async def _room(db: AsyncSession, user_id: int, day: date) -> None:
    count = await db.scalar(
        select(func.count()).where(PlanDish.user_id == user_id, PlanDish.day == day)
    )
    if (count or 0) >= MAX_DISHES:
        raise PlanError(f"На один день можно поставить не больше {MAX_DISHES} блюд.")


async def _usual(db: AsyncSession, recipe_ids: Sequence[int]) -> dict[int, int]:
    rows = await db.execute(
        select(Recipe.id, RecipeRevision.servings)
        .join(RecipeRevision, RecipeRevision.id == Recipe.published_revision_id)
        .where(Recipe.id.in_(recipe_ids))
    )
    return {recipe_id: servings for recipe_id, servings in rows}


async def add(db: AsyncSession, user_id: int, slug: str, day: str, servings: str) -> None:
    """Put a recipe on a day; when it is there already, only its servings change."""
    on, wanted = _open_day(day), _number(servings)
    recipe_id = await published(db, slug, user_id)
    if recipe_id is None:
        raise PlanError("Этого рецепта больше нет.")
    await _lock(db, user_id)
    there = await db.scalar(
        select(PlanDish).where(
            PlanDish.user_id == user_id, PlanDish.day == on, PlanDish.recipe_id == recipe_id
        )
    )
    number = wanted or (await _usual(db, [recipe_id]))[recipe_id]
    if there is not None:
        there.servings = number
    else:
        await _room(db, user_id, on)
        db.add(PlanDish(user_id=user_id, day=on, recipe_id=recipe_id, servings=number))
    await db.commit()


async def _own(db: AsyncSession, user_id: int, dish_id: int) -> PlanDish | None:
    return await db.scalar(
        select(PlanDish).where(PlanDish.id == dish_id, PlanDish.user_id == user_id)
    )


async def edit(db: AsyncSession, user_id: int, dish_id: int, day: str, servings: str) -> bool:
    """Another day or another number of servings. False when there is no such dish."""
    await _lock(db, user_id)
    dish = await _own(db, user_id, dish_id)
    if dish is None:
        return False
    if (number := _number(servings)) is not None:
        dish.servings = number
    if day and day != dish.day.isoformat():
        on = _open_day(day)
        await _room(db, user_id, on)
        taken = await db.scalar(
            select(PlanDish.id).where(
                PlanDish.user_id == user_id,
                PlanDish.day == on,
                PlanDish.recipe_id == dish.recipe_id,
            )
        )
        if taken is not None:
            raise PlanError("Это блюдо уже стоит на выбранном дне.")
        dish.day = on
    await db.commit()
    return True


async def remove(db: AsyncSession, user_id: int, dish_id: int) -> bool:
    gone = await db.scalar(
        delete(PlanDish)
        .where(PlanDish.id == dish_id, PlanDish.user_id == user_id)
        .returning(PlanDish.id)
    )
    await db.commit()
    return gone is not None


async def copy(db: AsyncSession, cache: Redis, user_id: int, start: date) -> int:
    """The dishes of the week before, on the same days of this one; past days stay as they are."""
    await _lock(db, user_id)
    first = max(today(), start)
    before = await _dishes(db, user_id, first - WEEK, start)
    seen = await _cards(db, cache, user_id, [dish.recipe_id for dish in before]) if before else {}
    there: defaultdict[date, int] = defaultdict(int)
    for dish in await _dishes(db, user_id, first, start + WEEK):
        there[dish.day] += 1
    rows = []
    for dish in before:
        day = dish.day + WEEK
        if dish.recipe_id in seen and there[day] < MAX_DISHES:
            there[day] += 1
            rows.append(
                {
                    "user_id": user_id,
                    "day": day,
                    "recipe_id": dish.recipe_id,
                    "servings": dish.servings,
                }
            )
    added = 0
    if rows:
        statement = insert(PlanDish).on_conflict_do_nothing(
            index_elements=["user_id", "day", "recipe_id"]
        )
        added = len((await db.scalars(statement.values(rows).returning(PlanDish.id))).all())
    await db.commit()
    return added


async def fill(
    db: AsyncSession, cache: Redis, user_id: int, start: date, chance: random.Random | None = None
) -> int:
    """A dish by one's taste on every day that is empty, from today on."""
    chance = chance or random.Random()  # noqa: S311 - a choice of dinner, not a secret
    await _lock(db, user_id)
    first, end = max(today(), start), start + WEEK
    planned = await _dishes(db, user_id, first - LATELY, end + WEEK)
    busy = {dish.day for dish in planned}
    empty = [first + n * DAY for n in range((end - first).days) if first + n * DAY not in busy]
    if not empty:
        return 0
    known = {dish.recipe_id for dish in planned}
    known |= set(await _cooked(db, user_id, today() - LATELY, today() + DAY))
    percents = await match.of_all(db, cache, user_id)
    found: list[search.Card] = []
    for kind in MAIN:
        # What the questionnaire forbids is left out by the search itself.
        query = search.Query(
            dish_type=kind, max_minutes=LONGEST, sort="match" if percents else "popular"
        )
        for _ in range(3):
            result = await search.run(db, query, user_id, percents)
            found += result.cards
            if not result.next_cursor:
                break
            query.cursor = result.next_cursor
    ids = {
        slug: recipe_id
        for recipe_id, slug in await db.execute(
            select(Recipe.id, Recipe.slug).where(Recipe.slug.in_([card.slug for card in found]))
        )
    }
    left = [card for card in found if ids[card.slug] not in known]
    order = {card.slug: n for n, card in enumerate(left)}
    if percents:
        left.sort(key=lambda card: (-percents.get(ids[card.slug], 0), order[card.slug]))
    servings = await _usual(db, [ids[card.slug] for card in left])
    last = ""
    added = 0
    for day in empty:
        # Not the same cuisine two days running, while there is something else.
        other = [card for card in left if not last or card.cuisine != last] or left
        if not other:
            break
        card = chance.choice(other[:BEST])
        left.remove(card)
        last = card.cuisine
        recipe_id = ids[card.slug]
        db.add(
            PlanDish(user_id=user_id, day=day, recipe_id=recipe_id, servings=servings[recipe_id])
        )
        added += 1
    await db.commit()
    return added


async def collect(db: AsyncSession, cache: Redis, user_id: int, start: date) -> int:
    """Products of the dishes from today on go to the shopping list: those not sent there yet.

    The same dish on two days comes as one, for all the servings together.
    """
    whose = shopping.Whose(user_id)
    await _lock(db, user_id)
    dishes = [
        dish
        for dish in await _dishes(db, user_id, max(today(), start), start + WEEK)
        if dish.listed != dish.servings
    ]
    seen = await _cards(db, cache, user_id, [dish.recipe_id for dish in dishes]) if dishes else {}
    dishes = [dish for dish in dishes if dish.recipe_id in seen]
    more: defaultdict[int, int] = defaultdict(int)
    for dish in dishes:
        more[dish.recipe_id] += dish.servings - dish.listed
        dish.listed = dish.servings
    there = set(
        await db.scalars(
            select(ShoppingRecipe.recipe_id).where(
                ShoppingRecipe.user_id == user_id, ShoppingRecipe.recipe_id.in_(more)
            )
        )
    )
    new: defaultdict[int, list[int]] = defaultdict(list)
    for recipe_id, servings in more.items():
        if recipe_id in there:
            waiting = await shopping.servings_of(db, whose, recipe_id) or 0
            total = min(waiting + servings, MAX_SERVINGS)
            # Fewer servings than were bought: nothing to buy and nothing to take away.
            if servings > 0 or waiting:
                await shopping.add_recipe(db, whose, recipe_id, max(total, 1))
        elif servings > 0:
            new[min(servings, MAX_SERVINGS)].append(recipe_id)
    for servings, recipe_ids in new.items():
        await shopping.add_new(db, whose, recipe_ids, servings)
    await db.commit()
    return len(more)


async def exported(db: AsyncSession, user_id: int) -> list[dict[str, object]]:
    rows = await db.execute(
        select(PlanDish.day, Recipe.slug, PlanDish.servings)
        .join(Recipe, Recipe.id == PlanDish.recipe_id)
        .where(PlanDish.user_id == user_id)
        .order_by(PlanDish.day, PlanDish.id)
    )
    return [
        {"day": day.isoformat(), "recipe": slug or "", "servings": servings}
        for day, slug, servings in rows
    ]
