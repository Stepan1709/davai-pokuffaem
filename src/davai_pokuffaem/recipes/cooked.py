"""«Я приготовил»: when a person cooked a recipe, and what their profile tells of it.

A post with the recipe says that it was cooked as well. The same dish counts once in twelve
hours, whichever way it was told, so that pressing again and again gains nothing.
"""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, status
from fastapi.responses import JSONResponse, Response
from sqlalchemy import case, delete, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts import limits
from davai_pokuffaem.accounts.dependencies import require_confirmed, require_user
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core.clock import ZONE
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.goals import service as goals
from davai_pokuffaem.match.models import DishOpinion, TasteSharing
from davai_pokuffaem.people import visibility
from davai_pokuffaem.recipes.favorites import published
from davai_pokuffaem.recipes.models import Cooked, Cuisine, Recipe, RecipeRevision
from davai_pokuffaem.snaps.models import Snap
from davai_pokuffaem.web.plain import plain

router = APIRouter(prefix="/cooked")
Db = Annotated[AsyncSession, Depends(get_db)]

PAUSE = timedelta(hours=12)
# The average is of the last days, so that it follows how one cooks now.
AVERAGE_DAYS = 30
OPINIONS = {"yes": 1, "ok": 0, "no": -1}
# One time says nothing of a favourite.
FAVOURITE_FROM = 2

_EVENTS = """
SELECT recipe_id, cooked_at AS at FROM cooked WHERE user_id = :user {marks}
UNION ALL
SELECT pr.recipe_id, p.created_at FROM post p JOIN post_recipe pr ON pr.post_id = p.id
 WHERE p.author_id = :user AND NOT p.hidden {posts}
"""
_OF_RECIPE = text(
    _EVENTS.format(marks="AND recipe_id = :recipe", posts="AND pr.recipe_id = :recipe")
)
_OF_PERSON = text(_EVENTS.format(marks="", posts=""))


@dataclass
class State:
    # Cooked less than twelve hours ago: the button waits.
    recent: bool
    until: datetime | None
    # Told by the button, so it can be taken back; a post is deleted as a post.
    undo: bool
    times: int
    # What the person said of the dish: "yes", "ok" or "no"; nobody else sees it.
    opinion: str | None = None
    # Compared with other dishes: it has a place in the top.
    placed: bool = False
    # The person shows their top: a liked dish is seen there by others.
    shown: bool = False


@dataclass
class Favourite:
    title: str
    slug: str
    times: int


@dataclass
class Cooking:
    """What a profile tells of a person's cooking."""

    dishes: int
    different: int
    per_day: float
    cuisine: str | None
    favourite: Favourite | None


def counted(times: Iterable[datetime]) -> list[datetime]:
    """Those that count: each at least twelve hours after the one counted before it."""
    kept: list[datetime] = []
    for at in sorted(times):
        if not kept or at - kept[-1] >= PAUSE:
            kept.append(at)
    return kept


async def state(db: AsyncSession, user_id: int, recipe_id: int) -> State:
    rows = await db.execute(_OF_RECIPE, {"user": user_id, "recipe": recipe_id})
    times = counted(row.at for row in rows)
    now = datetime.now(UTC)
    said = (
        await db.execute(
            select(DishOpinion.liked, DishOpinion.place).where(
                DishOpinion.user_id == user_id, DishOpinion.recipe_id == recipe_id
            )
        )
    ).first()
    liked, placed = (said.liked, said.place is not None) if said else (None, False)
    shown = bool(await db.scalar(select(TasteSharing.top).where(TasteSharing.user_id == user_id)))
    opinion = next((word for word, value in OPINIONS.items() if value == liked), None)
    if not times or now - times[-1] >= PAUSE:
        return State(False, None, False, len(times), opinion, placed, shown)
    marked = await db.scalar(
        select(func.min(Cooked.cooked_at)).where(
            Cooked.user_id == user_id,
            Cooked.recipe_id == recipe_id,
            Cooked.cooked_at > now - PAUSE,
        )
    )
    undo = marked is not None and not await _shown_since(db, user_id, recipe_id, marked)
    return State(True, times[-1] + PAUSE, undo, len(times), opinion, placed, shown)


async def _shown_since(db: AsyncSession, user_id: int, recipe_id: int, at: datetime) -> bool:
    """A mark with a photo stays while the photo does: it is what the photo is of."""
    return (
        await db.scalar(
            select(Snap.id)
            .where(Snap.author_id == user_id, Snap.recipe_id == recipe_id, Snap.created_at >= at)
            .limit(1)
        )
        is not None
    )


async def moments(db: AsyncSession, person_id: int) -> dict[int, list[datetime]]:
    """When each recipe was cooked, those times that count, in order."""
    told: dict[int, list[datetime]] = {}
    for recipe_id, at in await db.execute(_OF_PERSON, {"user": person_id}):
        told.setdefault(recipe_id, []).append(at)
    return {recipe_id: counted(at) for recipe_id, at in told.items()}


async def cooking(db: AsyncSession, person_id: int, viewer_id: int | None) -> Cooking:
    times = await moments(db, person_id)
    every = [at for found in times.values() for at in found]
    if not every:
        return Cooking(0, 0, 0, None, None)

    today = datetime.now(ZONE).date()
    days = min((today - min(every).astimezone(ZONE).date()).days + 1, AVERAGE_DAYS)
    since = today - timedelta(days=days - 1)
    lately = sum(at.astimezone(ZONE).date() >= since for at in every)

    rows = (
        await db.execute(
            select(Recipe, RecipeRevision.title, Cuisine.name)
            .join(RecipeRevision, RecipeRevision.id == Recipe.published_revision_id)
            .outerjoin(Cuisine, Cuisine.id == RecipeRevision.cuisine_id)
            .where(Recipe.id.in_(times))
        )
    ).all()
    cuisines: Counter[str] = Counter()
    for recipe, _, cuisine in rows:
        if cuisine:
            cuisines[cuisine] += len(times[recipe.id])
    best = max(cuisines.items(), key=lambda item: (item[1], item[0]), default=None)

    # The most cooked, of equals the one cooked last, if the reader may open it.
    favourite = None
    for recipe, title, _ in sorted(
        rows, key=lambda row: (len(times[row[0].id]), times[row[0].id][-1]), reverse=True
    ):
        often = len(times[recipe.id])
        if often < FAVOURITE_FROM:
            break
        if not recipe.hidden and await visibility.can_see(
            db, recipe.visibility, recipe.author_id, viewer_id
        ):
            favourite = Favourite(title, recipe.slug or "", often)
            break
    return Cooking(
        dishes=len(every),
        different=len(times),
        per_day=round(lately / days, 1),
        cuisine=best[0] if best and best[1] >= FAVOURITE_FROM else None,
        favourite=favourite,
    )


async def exported(db: AsyncSession, user_id: int) -> list[dict[str, str]]:
    rows = await db.execute(
        select(Recipe.slug, Cooked.cooked_at)
        .join(Recipe, Recipe.id == Cooked.recipe_id)
        .where(Cooked.user_id == user_id)
        .order_by(Cooked.cooked_at, Recipe.id)
    )
    return [{"recipe": slug or "", "cooked_at": at.isoformat()} for slug, at in rows]


async def _answer(db: AsyncSession, user_id: int, recipe_id: int) -> Response:
    return JSONResponse(plain(await state(db, user_id, recipe_id)))


@router.post("/{slug}/add", dependencies=[Depends(limits.cooking)])
async def add(db: Db, user: Annotated[User, Depends(require_confirmed)], slug: str) -> Response:
    recipe_id = await published(db, slug, user.id)
    if recipe_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    # Two presses at the same moment: the second waits here and then sees the first.
    await db.execute(select(func.pg_advisory_xact_lock(user.id, recipe_id)))
    if not (await state(db, user.id, recipe_id)).recent:
        db.add(Cooked(user_id=user.id, recipe_id=recipe_id, cooked_at=datetime.now(UTC)))
        await db.flush()
        await goals.refresh(db, user.id)
    await db.commit()
    return await _answer(db, user.id, recipe_id)


@router.post("/{slug}/remove", dependencies=[Depends(verify_csrf)])
async def remove(db: Db, user: Annotated[User, Depends(require_user)], slug: str) -> Response:
    """Take back a mark of the last twelve hours; the older ones stay, and one with a photo."""
    recipe_id = await db.scalar(select(Recipe.id).where(Recipe.slug == slug))
    if recipe_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    if (await state(db, user.id, recipe_id)).undo:
        await db.execute(
            delete(Cooked).where(
                Cooked.user_id == user.id,
                Cooked.recipe_id == recipe_id,
                Cooked.cooked_at > datetime.now(UTC) - PAUSE,
            )
        )
        if not (await state(db, user.id, recipe_id)).times:
            # Of a dish never cooked there is nothing to say.
            await _forget_opinion(db, user.id, recipe_id)
        await db.commit()
    return await _answer(db, user.id, recipe_id)


async def _forget_opinion(db: AsyncSession, user_id: int, recipe_id: int) -> None:
    await db.execute(
        delete(DishOpinion).where(
            DishOpinion.user_id == user_id, DishOpinion.recipe_id == recipe_id
        )
    )


@router.post("/{slug}/opinion", dependencies=[Depends(verify_csrf)])
async def say(
    db: Db,
    user: Annotated[User, Depends(require_confirmed)],
    slug: str,
    value: Annotated[str, Form()] = "",
) -> Response:
    """«Понравилось?» about a dish one has cooked; an empty answer takes the former one back."""
    recipe_id = await published(db, slug, user.id)
    if recipe_id is None or not (await state(db, user.id, recipe_id)).times:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    if value and value not in OPINIONS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Выберите один из ответов.")
    if value:
        said = {"liked": OPINIONS[value], "created_at": func.now()}
        # The place was among the former answers; the same answer again keeps it.
        place = case((DishOpinion.liked == OPINIONS[value], DishOpinion.place), else_=None)
        await db.execute(
            insert(DishOpinion)
            .values(user_id=user.id, recipe_id=recipe_id, **said)
            .on_conflict_do_update(
                index_elements=["user_id", "recipe_id"], set_={**said, "place": place}
            )
        )
    else:
        await _forget_opinion(db, user.id, recipe_id)
    await db.commit()
    return await _answer(db, user.id, recipe_id)
