"""Assemble the sets of the coming days from what is published."""

from collections.abc import Collection as Many
from datetime import date, datetime, timedelta

from sqlalchemy import Integer, String, bindparam, delete, select, text
from sqlalchemy.dialects.postgresql import ARRAY, insert
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.collections.models import Collection, CollectionItem
from davai_pokuffaem.content.completeness import COLLECTABLE
from davai_pokuffaem.core.clock import ZONE
from davai_pokuffaem.people.visibility import visible_sql
from davai_pokuffaem.recipes.models import Recipe

DAILY = "daily"
# A snack is salads, starters and the like: a light fourth dish of the day.
SLOTS = {"breakfast": "Завтрак", "lunch": "Обед", "dinner": "Ужин", "snack": "Перекус"}
DAYS_AHEAD = 7
NO_REPEAT_DAYS = 30


def today() -> date:
    return datetime.now(ZONE).date()


def is_birthday(day: int | None, month: int | None, on: date) -> bool:
    if day is None or month is None:
        return False
    if (day, month) == (29, 2) and (on + timedelta(days=1)).month == 3:
        return on.month == 2
    return (on.day, on.month) == (day, month)


# A dish not served close to the date comes first; if all were, the one served furthest from it.
_PICK = text(
    """
    SELECT rs.recipe_id FROM recipe_search rs
    JOIN recipe r ON r.id = rs.recipe_id
    JOIN dish_type dt ON dt.id = rs.dish_type_id
    JOIN recipe_revision rr ON rr.id = rs.revision_id
    LEFT JOIN LATERAL (
        SELECT min(abs(c.day - CAST(:day AS date))) AS near
        FROM collection_item i JOIN collection c ON c.id = i.collection_id
        WHERE c.kind = 'daily' AND i.recipe_id = rs.recipe_id AND c.day <> CAST(:day AS date)
    ) used ON true
    WHERE NOT r.hidden AND r.published_revision_id = rs.revision_id AND dt.code = :dish
        AND __COMPLETE__
        AND NOT rs.recipe_id = ANY(:taken)
        AND NOT rs.required_tags && :tags AND NOT rs.required_ingredient_ids && :products
        AND __VISIBLE__
    ORDER BY coalesce(used.near < :window, false),
        CASE WHEN used.near < :window THEN -used.near ELSE 0 END,
        md5(rs.recipe_id || ':' || CAST(:day AS text))
    LIMIT 1
    """.replace("__COMPLETE__", COLLECTABLE).replace("__VISIBLE__", visible_sql("r", ":viewer"))
).bindparams(
    bindparam("taken", type_=ARRAY(Integer)),
    bindparam("tags", type_=ARRAY(String)),
    bindparam("products", type_=ARRAY(Integer)),
)


async def pick(
    db: AsyncSession,
    dish: str,
    day: date,
    taken: Many[int] = (),
    tags: Many[str] = (),
    products: Many[int] = (),
    viewer: int | None = None,
) -> int | None:
    """A visible recipe of this kind of dish for the date, or None if there is none.

    Shared sets have no viewer and take only public recipes; the set of one reader may take
    recipes that their authors show to followers only.
    """
    found: int | None = await db.scalar(
        _PICK,
        {
            "dish": dish,
            "day": day,
            "window": NO_REPEAT_DAYS,
            "taken": list(taken),
            "tags": list(tags),
            "products": list(products),
            "viewer": viewer,
        },
    )
    return found


async def _daily(db: AsyncSession, day: date) -> Collection:
    await db.execute(
        insert(Collection)
        .values(kind=DAILY, day=day)
        .on_conflict_do_nothing(index_elements=["day"], index_where=text("kind = 'daily'"))
    )
    found = await db.scalar(
        select(Collection).where(Collection.kind == DAILY, Collection.day == day)
    )
    assert found is not None  # noqa: S101 - just inserted or already there
    return found


async def week(db: AsyncSession, start: date) -> None:
    """Fill the empty slots of the coming days. Running it again changes nothing."""
    for offset in range(DAYS_AHEAD):
        day = start + timedelta(days=offset)
        collection = await _daily(db, day)
        if collection.manual:
            continue
        # A recipe hidden or left incomplete since the last run gives up its place.
        visible = text(
            "SELECT r.id FROM recipe r JOIN recipe_revision rr ON rr.id = r.published_revision_id"  # noqa: S608 - constants only
            f" WHERE NOT r.hidden AND r.visibility = 'public' AND {COLLECTABLE}"
        ).columns(Recipe.id)
        await db.execute(
            delete(CollectionItem).where(
                CollectionItem.collection_id == collection.id,
                CollectionItem.recipe_id.not_in(visible),
            )
        )
        rows = await db.execute(
            select(CollectionItem.slot, CollectionItem.recipe_id).where(
                CollectionItem.collection_id == collection.id
            )
        )
        filled = {slot: recipe_id for slot, recipe_id in rows}
        for slot in SLOTS:
            if slot in filled:
                continue
            recipe_id = await pick(db, slot, day, filled.values())
            if recipe_id is None:
                continue
            filled[slot] = recipe_id
            await db.execute(
                insert(CollectionItem)
                .values(collection_id=collection.id, slot=slot, position=0, recipe_id=recipe_id)
                .on_conflict_do_nothing()
            )
    await db.commit()
