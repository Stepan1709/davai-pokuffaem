"""Counting challenges and showing them.

Nobody signs up: a post with a photo and a recipe that fits makes its author a participant.
The same recipe counts once. What is counted is kept in a table; it is brought up to date
after every post of a person, and by the worker for all that changes otherwise (a post
hidden, a recipe rewritten). After the end it is counted once more and never again.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.challenges.models import Challenge, ChallengeResult
from davai_pokuffaem.core import notifications
from davai_pokuffaem.core.clock import ZONE
from davai_pokuffaem.core.storage import Storage
from davai_pokuffaem.ingredients.models import Ingredient, Tag
from davai_pokuffaem.people import service as people
from davai_pokuffaem.people.models import ACTIVE, Follow
from davai_pokuffaem.recipes.models import Cuisine, DishType

WITH, WITHOUT, ONLY = "with", "without", "only"
LEADERS = 10
FITTING = 12
PAST = 20

# The product of a line is one of those listed, a kind of one, or has a tag listed.
_LISTED = """(i.id = ANY(c.product_ids) OR coalesce(i.parent_id = ANY(c.product_ids), false)
  OR EXISTS (SELECT 1 FROM ingredient_tag it
              WHERE it.ingredient_id = i.id AND it.tag_id = ANY(c.tag_ids)))"""
_LINE = """EXISTS (SELECT 1 FROM recipe_ingredient ri JOIN ingredient i ON i.id = ri.ingredient_id
   WHERE ri.revision_id = rr.id AND {condition})"""
# Of the challenge c, the recipe r and its published text rr.
_FITS = f"""NOT r.hidden AND r.visibility = 'public'
 AND (cardinality(c.cuisine_ids) = 0 OR rr.cuisine_id = ANY(c.cuisine_ids))
 AND (cardinality(c.dish_type_ids) = 0 OR rr.dish_type_id = ANY(c.dish_type_ids))
 AND (cardinality(c.words) = 0 OR EXISTS (SELECT 1 FROM unnest(c.words) w
      WHERE strpos(translate(lower(rr.title), 'ё', 'е'), w) > 0))
 AND CASE c.mode
     WHEN 'with' THEN {_LINE.format(condition=_LISTED)}
     WHEN 'without' THEN NOT {_LINE.format(condition=_LISTED)}
     WHEN 'only' THEN NOT {_LINE.format(condition="NOT " + _LISTED)}
     ELSE true END"""  # noqa: S608 (only constants)
_DISHES = f"""SELECT p.author_id AS user_id, pr.recipe_id, min(p.created_at) AS at,
       min(p.id) AS post_id, min(rr.title) AS title
  FROM challenge c
  JOIN post p ON p.created_at >= c.starts::timestamp AT TIME ZONE 'Europe/Moscow'
             AND p.created_at < (c.ends + 1)::timestamp AT TIME ZONE 'Europe/Moscow'
  JOIN post_recipe pr ON pr.post_id = p.id
  JOIN recipe r ON r.id = pr.recipe_id
  JOIN recipe_revision rr ON rr.id = r.published_revision_id
 WHERE c.id = :id AND (CAST(:author AS integer) IS NULL OR p.author_id = :author)
   AND NOT p.hidden AND EXISTS (SELECT 1 FROM post_photo f WHERE f.post_id = p.id)
   AND {_FITS}
 GROUP BY p.author_id, pr.recipe_id"""  # noqa: S608 (only constants)
_COUNT = text(f"""
WITH dish AS MATERIALIZED ({_DISHES}), kept AS (
    INSERT INTO challenge_result (challenge_id, user_id, dishes, reached_at)
    SELECT :id, user_id, count(*), max(at) FROM dish GROUP BY user_id
    ON CONFLICT (challenge_id, user_id)
    DO UPDATE SET dishes = excluded.dishes, reached_at = excluded.reached_at
)
DELETE FROM challenge_result
 WHERE challenge_id = :id AND (CAST(:author AS integer) IS NULL OR user_id = :author)
   AND user_id NOT IN (SELECT user_id FROM dish)""")  # noqa: S608
_REACHED = text("""
UPDATE challenge_result x
   SET done = CASE WHEN c.shared
       THEN (SELECT sum(dishes) FROM challenge_result WHERE challenge_id = c.id) >= c.target
       ELSE x.dishes >= c.target END
  FROM challenge c WHERE c.id = :id AND x.challenge_id = c.id""")
_TELL = text(
    "UPDATE challenge_result SET told = true"
    " WHERE challenge_id = :id AND done AND NOT told RETURNING user_id"
)
_FITTING = text(f"""
SELECT r.slug, rr.title FROM challenge c, recipe r
  JOIN recipe_revision rr ON rr.id = r.published_revision_id
 WHERE c.id = :id AND {_FITS} ORDER BY r.like_count DESC, r.id DESC LIMIT :limit""")  # noqa: S608
_HOW_MANY = text(f"""
SELECT c.id, count(*) FROM challenge c, recipe r
  JOIN recipe_revision rr ON rr.id = r.published_revision_id
 WHERE c.id = ANY(:ids) AND {_FITS} GROUP BY c.id""")  # noqa: S608
_COUNTED = text(f"SELECT post_id, title FROM ({_DISHES}) d ORDER BY at")  # noqa: S608


def today() -> date:
    return datetime.now(ZONE).date()


# --- counting


async def _recount(db: AsyncSession, challenge_id: int, author_id: int | None = None) -> None:
    """Count anew, for everyone or for one author. The row is locked: one count at a time."""
    challenge = await db.scalar(
        select(Challenge)
        .where(Challenge.id == challenge_id, Challenge.settled_at.is_(None))
        .with_for_update()
    )
    if challenge is None:
        return
    await db.execute(_COUNT, {"id": challenge_id, "author": author_id})
    await db.execute(_REACHED, {"id": challenge_id})
    said = (
        f"Общая цель челленджа «{challenge.title}» достигнута!"
        if challenge.shared
        else f"Челлендж «{challenge.title}» пройден!"
    )
    for user_id in (await db.scalars(_TELL, {"id": challenge_id})).all():
        notifications.add(
            db, user_id, f"{said} Значок уже в вашем профиле.", f"/challenges/{challenge_id}"
        )


async def refresh(db: AsyncSession, author_id: int) -> None:
    """After a person wrote, changed or deleted a post."""
    now = today()
    running = await db.scalars(
        select(Challenge.id)
        .where(Challenge.starts <= now, Challenge.ends >= now)
        .order_by(Challenge.id)
    )
    for challenge_id in running.all():
        await _recount(db, challenge_id, author_id)
    await db.commit()


async def recount_all(db: AsyncSession) -> None:
    """Everything that is going on, and for the last time what has just ended."""
    now = today()
    waiting = await db.scalars(
        select(Challenge)
        .where(Challenge.starts <= now, Challenge.settled_at.is_(None))
        .order_by(Challenge.id)
    )
    for challenge in waiting.all():
        await _recount(db, challenge.id)
        if challenge.ends < now:
            challenge.settled_at = func.now()
        await db.commit()


# --- showing


@dataclass
class Shown:
    id: int
    title: str
    description: str
    badge: str
    shared: bool
    target: int
    starts: date
    ends: date
    # Days still to go, today included; nothing before the start and after the end.
    days_left: int | None
    # Dishes of everyone together and how many people cooked them.
    total: int
    people: int
    # The reader's own dishes.
    mine: int = 0
    done: bool = False


@dataclass
class Place:
    place: int
    face: people.Face
    dishes: int
    done: bool


@dataclass
class Mine:
    place: int
    dishes: int
    done: bool


async def shown(
    db: AsyncSession, challenges: Sequence[Challenge], viewer_id: int | None
) -> list[Shown]:
    ids = [c.id for c in challenges]
    totals = {
        row[0]: (row[1], row[2])
        for row in await db.execute(
            select(ChallengeResult.challenge_id, func.sum(ChallengeResult.dishes), func.count())
            .where(ChallengeResult.challenge_id.in_(ids))
            .group_by(ChallengeResult.challenge_id)
        )
    }
    own = {
        row.challenge_id: row
        for row in await db.scalars(
            select(ChallengeResult).where(
                ChallengeResult.challenge_id.in_(ids), ChallengeResult.user_id == viewer_id
            )
        )
    }
    now = today()
    found = []
    for c in challenges:
        total, count = totals.get(c.id, (0, 0))
        mine = own.get(c.id)
        found.append(
            Shown(
                id=c.id,
                title=c.title,
                description=c.description,
                badge=c.badge,
                shared=c.shared,
                target=c.target,
                starts=c.starts,
                ends=c.ends,
                days_left=(c.ends - now).days + 1 if c.starts <= now <= c.ends else None,
                total=total,
                people=count,
                mine=mine.dishes if mine else 0,
                done=mine.done if mine else False,
            )
        )
    return found


async def current(db: AsyncSession, viewer_id: int | None) -> list[Shown]:
    now = today()
    found = await db.scalars(
        select(Challenge)
        .where(Challenge.starts <= now, Challenge.ends >= now)
        .order_by(Challenge.ends, Challenge.id)
    )
    return await shown(db, found.all(), viewer_id)


async def upcoming(db: AsyncSession) -> list[Shown]:
    found = await db.scalars(
        select(Challenge).where(Challenge.starts > today()).order_by(Challenge.starts, Challenge.id)
    )
    return await shown(db, found.all(), None)


async def past(db: AsyncSession, viewer_id: int | None) -> list[Shown]:
    found = await db.scalars(
        select(Challenge)
        .where(Challenge.ends < today())
        .order_by(Challenge.ends.desc(), Challenge.id.desc())
        .limit(PAST)
    )
    return await shown(db, found.all(), viewer_id)


async def _names(db: AsyncSession, column: object, ids: list[int]) -> str:
    table = column.class_  # type: ignore[attr-defined]
    found = await db.scalars(select(column).where(table.id.in_(ids)).order_by(column))  # type: ignore[call-overload]
    return ", ".join(found)


async def rules(db: AsyncSession, challenge: Challenge) -> list[str]:
    """The conditions in words, for readers."""
    said = []
    products = [
        names
        for column, ids in ((Ingredient.name, challenge.product_ids), (Tag.name, challenge.tag_ids))
        if ids and (names := await _names(db, column, ids))
    ]
    start = {
        WITH: "Есть хотя бы один из продуктов",
        WITHOUT: "Без продуктов",
        ONLY: "Только из продуктов",
    }.get(challenge.mode)
    if start:
        said.append(f"{start}: {', '.join(products)}")
    if challenge.cuisine_ids:
        said.append(f"Кухня: {await _names(db, Cuisine.name, challenge.cuisine_ids)}")
    if challenge.dish_type_ids:
        said.append(f"Тип блюда: {await _names(db, DishType.name, challenge.dish_type_ids)}")
    if challenge.words:
        said.append("В названии рецепта есть: " + ", ".join(f"«{w}»" for w in challenge.words))
    return said


async def fitting(db: AsyncSession, challenge_id: int) -> list[dict[str, str]]:
    """Some recipes that count, the most liked first."""
    rows = await db.execute(_FITTING, {"id": challenge_id, "limit": FITTING})
    return [{"slug": slug, "title": title} for slug, title in rows]


async def how_many_fit(db: AsyncSession, ids: list[int]) -> dict[int, int]:
    return {row[0]: row[1] for row in await db.execute(_HOW_MANY, {"ids": ids})}


async def counted(db: AsyncSession, challenge_id: int, user_id: int) -> list[dict[str, object]]:
    """The dishes of a person that count, with the posts that show them."""
    rows = await db.execute(_COUNTED, {"id": challenge_id, "author": user_id})
    return [{"post_id": post_id, "title": title} for post_id, title in rows]


async def standing(
    db: AsyncSession, storage: Storage, challenge: Challenge, viewer_id: int | None
) -> tuple[list[Place], Mine | None]:
    """The first ones and the place of the reader; for a shared goal places are not told."""
    order = (ChallengeResult.dishes.desc(), ChallengeResult.reached_at, ChallengeResult.user_id)
    placed = (
        select(ChallengeResult, func.row_number().over(order_by=order).label("place"))
        .where(ChallengeResult.challenge_id == challenge.id)
        .subquery()
    )
    own = (await db.execute(select(placed).where(placed.c.user_id == viewer_id))).first()
    mine = Mine(own.place, own.dishes, own.done) if own else None
    if challenge.shared:
        return [], mine
    rows = (
        await db.execute(
            select(User, placed.c.place, placed.c.dishes, placed.c.done)
            .join(placed, placed.c.user_id == User.id)
            .order_by(placed.c.place)
            .limit(LEADERS)
        )
    ).all()
    followed = set(
        await db.scalars(
            select(Follow.followee_id).where(
                Follow.follower_id == viewer_id,
                Follow.status == ACTIVE,
                Follow.followee_id.in_([row[0].id for row in rows]),
            )
        )
    )
    leaders = []
    for person, place, dishes, done in rows:
        face = people.face(person, storage)
        # A closed profile takes part under its nickname; the name is for its followers.
        if person.closed and person.id != viewer_id and person.id not in followed:
            face = replace(face, name=person.handle)
        leaders.append(Place(place, face, dishes, done))
    return leaders, mine


async def badges(db: AsyncSession, user_id: int) -> list[dict[str, object]]:
    rows = await db.scalars(
        select(Challenge)
        .join(ChallengeResult, ChallengeResult.challenge_id == Challenge.id)
        .where(ChallengeResult.user_id == user_id, ChallengeResult.done)
        .order_by(Challenge.ends.desc(), Challenge.id.desc())
    )
    return [{"id": c.id, "title": c.title, "badge": c.badge} for c in rows]


async def exported(db: AsyncSession, user_id: int) -> list[dict[str, object]]:
    rows = await db.execute(
        select(Challenge.title, ChallengeResult.dishes, ChallengeResult.done)
        .join(ChallengeResult, ChallengeResult.challenge_id == Challenge.id)
        .where(ChallengeResult.user_id == user_id)
        .order_by(Challenge.starts, Challenge.id)
    )
    return [{"title": title, "dishes": dishes, "badge": done} for title, dishes, done in rows]
