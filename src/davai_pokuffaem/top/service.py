"""«Мой топ блюд»: dishes one has cooked, in the order of how much they were liked.

After «Понравилось?» come up to three questions, each «better or worse than that one», and the
dish gets its place. Dishes, desserts and drinks are never compared with each other. Others see the
liked ones alone and only when the person has allowed it: behind a recipe there is its author.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field

from redis.asyncio import Redis
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.catalog import search
from davai_pokuffaem.core.storage import Storage
from davai_pokuffaem.match import scoring
from davai_pokuffaem.match import service as match
from davai_pokuffaem.match.models import DishOpinion, TasteSharing
from davai_pokuffaem.people import service as people
from davai_pokuffaem.people.models import ACTIVE, Follow

QUESTIONS = 3
LIKED, SO_SO, NOT = 1, 0, -1
# The points of an answer: of the first one and of the last one.
BANDS = {LIKED: (10.0, 7.0), SO_SO: (6.9, 4.0)}
# The same step for the first few dishes, so that the second of two is not the worst.
EVEN = 5
DISHES, DESSERTS, DRINKS = "dishes", "desserts", "drinks"
GROUPS = {DISHES: "Блюда", DESSERTS: "Десерты", DRINKS: "Напитки"}
_KINDS = {"dessert": DESSERTS, "drink": DRINKS}
# So many of each are shown in a profile; so many people on the page of the top.
IN_PROFILE = 10
FRIENDS = 30


def points(liked: int, index: int, count: int) -> float:
    first, last = BANDS[liked]
    return round(first - (first - last) * index / max(count - 1, EVEN - 1), 1)


async def _groups(db: AsyncSession, recipe_ids: Sequence[int]) -> dict[int, str]:
    rows = await db.execute(
        text(
            "SELECT rs.recipe_id, d.code FROM recipe_search rs"
            " LEFT JOIN dish_type d ON d.id = rs.dish_type_id WHERE rs.recipe_id = ANY(:ids)"
        ),
        {"ids": list(recipe_ids)},
    )
    return {recipe_id: _KINDS.get(code, DISHES) for recipe_id, code in rows}


async def _opinions(db: AsyncSession, user_id: int) -> list[DishOpinion]:
    """The best first; those not compared yet after them, the last said first."""
    found = await db.scalars(
        select(DishOpinion)
        .where(DishOpinion.user_id == user_id)
        .order_by(
            DishOpinion.liked.desc(),
            DishOpinion.place.nulls_last(),
            DishOpinion.created_at.desc(),
            DishOpinion.recipe_id,
        )
    )
    return list(found)


# --- comparing


@dataclass
class Step:
    """The next question, or the place the dish has got."""

    # The dish to compare with: its address and title.
    slug: str | None = None
    title: str | None = None
    group: str | None = None
    place: int | None = None
    points: float | None = None


async def compare(
    db: AsyncSession, user_id: int, recipe_id: int, answers: Sequence[tuple[str, bool]], skip: bool
) -> Step | None:
    """Go on by the answers given so far: (the other dish, whether this one is better).

    None when the person has said nothing of the dish.
    """
    # Two places at once: the second waits and sees the first.
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtext("top"), user_id)))
    every = await _opinions(db, user_id)
    mine = next((one for one in every if one.recipe_id == recipe_id), None)
    if mine is None:
        return None
    if mine.liked == NOT:
        return Step()
    row = [
        one
        for one in every
        if one.liked == mine.liked and one.place is not None and one is not mine
    ]
    groups = await _groups(db, [recipe_id, *(one.recipe_id for one in row)])
    group = groups.get(recipe_id, DISHES)
    cards = await search.by_ids(db, [one.recipe_id for one in row], user_id)
    # Only what can be opened is asked about.
    peers = [one for one in row if groups.get(one.recipe_id) == group and one.recipe_id in cards]
    low, high = 0, len(peers)
    at = {cards[one.recipe_id].slug: n for n, one in enumerate(peers)}
    told = 0
    for slug, better in answers[:QUESTIONS]:
        index = at.get(slug)
        if index is None:
            continue
        told += 1
        if better:
            high = max(low, min(high, index))
        else:
            low = min(high, max(low, index + 1))
    if skip and not told:
        return Step()
    middle = (low + high) // 2
    if low < high and told < QUESTIONS and not skip:
        card = cards[peers[middle].recipe_id]
        return Step(card.slug, card.title, group)

    if middle < len(peers):
        row.insert(row.index(peers[middle]), mine)
    elif peers:
        row.insert(row.index(peers[-1]) + 1, mine)
    else:
        row.append(mine)
    for n, one in enumerate(row, 1):
        one.place = n
    await db.commit()
    same = [one for one in row if one is mine or groups.get(one.recipe_id) == group]
    index = same.index(mine)
    above = 0
    if mine.liked == SO_SO:
        liked = [one for one in every if one.liked == LIKED and one.place is not None]
        kinds = await _groups(db, [one.recipe_id for one in liked])
        above = sum(kinds.get(one.recipe_id) == group for one in liked)
    return Step(group=group, place=above + index + 1, points=points(mine.liked, index, len(same)))


# --- showing


@dataclass
class Placed:
    card: search.Card
    points: float


@dataclass
class Top:
    code: str
    title: str
    dishes: list[Placed] = field(default_factory=list)
    # For the owner alone: not compared yet, and not liked.
    waiting: list[search.Card] = field(default_factory=list)
    bad: list[search.Card] = field(default_factory=list)


async def tops(db: AsyncSession, owner_id: int, viewer_id: int | None, *, whole: bool) -> list[Top]:
    """All three, those that have something. `whole` is for the owner; others see what was liked."""
    every = await _opinions(db, owner_id)
    if not whole:
        every = [one for one in every if one.liked == LIKED and one.place is not None]
    ids = [one.recipe_id for one in every]
    if not ids:
        return []
    groups = await _groups(db, ids)
    cards = await search.by_ids(db, ids, viewer_id)
    found = {code: Top(code, title) for code, title in GROUPS.items()}
    sizes: dict[tuple[str, int], int] = {}
    for one in every:
        if one.place is not None:
            key = groups.get(one.recipe_id, DISHES), one.liked
            sizes[key] = sizes.get(key, 0) + 1
    seen: dict[tuple[str, int], int] = {}
    for one in every:
        group = groups.get(one.recipe_id, DISHES)
        card = cards.get(one.recipe_id)
        if one.liked != NOT and one.place is not None:
            index = seen.get((group, one.liked), 0)
            seen[group, one.liked] = index + 1
            if card is not None:
                mark = points(one.liked, index, sizes[group, one.liked])
                found[group].dishes.append(Placed(card, mark))
        elif card is not None:
            (found[group].bad if one.liked == NOT else found[group].waiting).append(card)
    if not whole:
        for top in found.values():
            top.dishes = top.dishes[:IN_PROFILE]
    return [top for top in found.values() if top.dishes or top.waiting or top.bad]


# --- what others may see


@dataclass
class Sharing:
    top: bool = False
    alike: bool = False


async def sharing(db: AsyncSession, user_id: int) -> Sharing:
    row = await db.get(TasteSharing, user_id)
    return Sharing(row.top, row.alike) if row else Sharing()


async def share(db: AsyncSession, user_id: int, chosen: Sharing) -> None:
    values = {"top": chosen.top, "alike": chosen.alike}
    await db.execute(
        insert(TasteSharing)
        .values(user_id=user_id, **values)
        .on_conflict_do_update(index_elements=["user_id"], set_=values)
    )
    await db.commit()


async def alike(db: AsyncSession, cache: Redis, one_id: int, other_id: int) -> int | None:
    """Of two people who have both allowed it and have told enough of their tastes."""
    allowed = await db.scalar(
        select(func.count()).where(
            TasteSharing.user_id.in_([one_id, other_id]), TasteSharing.alike.is_(True)
        )
    )
    if one_id == other_id or allowed != 2:
        return None
    one, other = [await match.taste_of(db, cache, id_) for id_ in (one_id, other_id)]
    return None if match.left(one) or match.left(other) else scoring.alike(one, other)


@dataclass
class Friend:
    face: people.Face
    percent: int


async def friends(db: AsyncSession, cache: Redis, storage: Storage, user_id: int) -> list[Friend]:
    """Those one follows, the nearest in taste first."""
    if not (await sharing(db, user_id)).alike:
        return []
    rows = await db.scalars(
        select(User)
        .join(Follow, Follow.followee_id == User.id)
        .join(TasteSharing, TasteSharing.user_id == User.id)
        .where(
            Follow.follower_id == user_id,
            Follow.status == ACTIVE,
            TasteSharing.alike.is_(True),
            User.hidden.is_(False),
        )
        .order_by(Follow.created_at.desc(), User.id)
        .limit(FRIENDS)
    )
    found = []
    for person in list(rows):
        percent = await alike(db, cache, user_id, person.id)
        if percent is not None:
            found.append(Friend(people.face(person, storage), percent))
    return sorted(found, key=lambda one: (-one.percent, one.face.handle))
