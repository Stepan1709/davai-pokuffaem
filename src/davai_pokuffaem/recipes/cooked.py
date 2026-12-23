"""«Я приготовил»: the days a person cooked a recipe, marked without writing a post."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import RedirectResponse, Response
from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import require_confirmed, require_user
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core.clock import ZONE
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.recipes.favorites import published
from davai_pokuffaem.recipes.models import Cooked, Recipe

router = APIRouter(prefix="/cooked")
Db = Annotated[AsyncSession, Depends(get_db)]

# A post with the recipe says that it was cooked as well; a mark and a post of one day are one time.
_TIMES = text("""
SELECT count(*) FROM (
    SELECT day FROM cooked WHERE user_id = :user AND recipe_id = :recipe
    UNION
    SELECT (p.created_at AT TIME ZONE CAST(:zone AS interval))::date
      FROM post p JOIN post_recipe pr ON pr.post_id = p.id
     WHERE p.author_id = :user AND pr.recipe_id = :recipe
) days
""")


@dataclass
class State:
    # Marked today: the button then takes the mark back.
    today: bool
    times: int


def _today() -> date:
    return datetime.now(ZONE).date()


async def state(db: AsyncSession, user_id: int, recipe_id: int) -> State:
    marked = await db.get(Cooked, (user_id, recipe_id, _today()))
    times = await db.scalar(
        _TIMES,
        {"user": user_id, "recipe": recipe_id, "zone": ZONE.utcoffset(None) or timedelta()},
    )
    return State(marked is not None, times or 0)


async def exported(db: AsyncSession, user_id: int) -> list[dict[str, str]]:
    rows = await db.execute(
        select(Recipe.slug, Cooked.day)
        .join(Recipe, Recipe.id == Cooked.recipe_id)
        .where(Cooked.user_id == user_id)
        .order_by(Cooked.day, Recipe.id)
    )
    return [{"recipe": slug or "", "day": day.isoformat()} for slug, day in rows]


@router.post("/{slug}/add", dependencies=[Depends(verify_csrf)])
async def add(db: Db, user: Annotated[User, Depends(require_confirmed)], slug: str) -> Response:
    recipe_id = await published(db, slug, user.id)
    if recipe_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    row = insert(Cooked).values(user_id=user.id, recipe_id=recipe_id, day=_today())
    await db.execute(row.on_conflict_do_nothing())
    await db.commit()
    return RedirectResponse(f"/recipe/{slug}/", status.HTTP_303_SEE_OTHER)


@router.post("/{slug}/remove", dependencies=[Depends(verify_csrf)])
async def remove(db: Db, user: Annotated[User, Depends(require_user)], slug: str) -> Response:
    """Take back the mark of today; those of other days stay."""
    mine = select(Recipe.id).where(Recipe.slug == slug)
    await db.execute(
        delete(Cooked).where(
            Cooked.user_id == user.id, Cooked.recipe_id.in_(mine), Cooked.day == _today()
        )
    )
    await db.commit()
    return RedirectResponse(f"/recipe/{slug}/", status.HTTP_303_SEE_OTHER)
