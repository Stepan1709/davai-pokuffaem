"""The list of recipes a user keeps."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import require_confirmed, require_user
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.recipes.models import Favorite, Recipe, RecipeRevision
from davai_pokuffaem.recipes.slug import PATTERN
from davai_pokuffaem.web.templating import render

router = APIRouter(prefix="/favorites")
Db = Annotated[AsyncSession, Depends(get_db)]
MAX_LISTED = 500


@dataclass
class Item:
    title: str
    slug: str
    hidden: bool


async def is_kept(db: AsyncSession, user_id: int, slug: str) -> bool:
    found = await db.scalar(
        select(Favorite.user_id)
        .join(Recipe, Recipe.id == Favorite.recipe_id)
        .where(Favorite.user_id == user_id, Recipe.slug == slug)
    )
    return found is not None


async def listed(db: AsyncSession, user_id: int) -> list[Item]:
    rows = await db.execute(
        select(RecipeRevision.title, Recipe.slug, Recipe.hidden)
        .select_from(Favorite)
        .join(Recipe, Recipe.id == Favorite.recipe_id)
        .join(RecipeRevision, RecipeRevision.id == Recipe.published_revision_id)
        .where(Favorite.user_id == user_id, Recipe.slug.is_not(None))
        .order_by(Favorite.created_at.desc())
        .limit(MAX_LISTED)
    )
    return [Item(title, slug, hidden) for title, slug, hidden in rows if slug]


async def slugs(db: AsyncSession, user_id: int) -> list[str]:
    rows = await db.scalars(
        select(Recipe.slug)
        .join(Favorite, Favorite.recipe_id == Recipe.id)
        .where(Favorite.user_id == user_id, Recipe.slug.is_not(None))
        .order_by(Favorite.created_at, Recipe.id)
    )
    return [slug for slug in rows if slug]


async def _published(db: AsyncSession, slug: str) -> int | None:
    if not PATTERN.fullmatch(slug):
        return None
    found: int | None = await db.scalar(
        select(Recipe.id).where(
            Recipe.slug == slug, Recipe.hidden.is_(False), Recipe.published_revision_id.is_not(None)
        )
    )
    return found


@router.get("", response_class=HTMLResponse)
async def page(request: Request, db: Db, user: Annotated[User, Depends(require_user)]) -> Response:
    context: dict[str, object] = {"items": await listed(db, user.id)}
    return await render(
        request, "favorites.html", context, headers={"Cache-Control": "private, no-store"}
    )


@router.post("/{slug}/add", dependencies=[Depends(verify_csrf)])
async def add(db: Db, user: Annotated[User, Depends(require_confirmed)], slug: str) -> Response:
    recipe_id = await _published(db, slug)
    if recipe_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    statement = insert(Favorite).values(user_id=user.id, recipe_id=recipe_id)
    await db.execute(statement.on_conflict_do_nothing())
    await db.commit()
    return RedirectResponse(f"/recipe/{slug}/", status.HTTP_303_SEE_OTHER)


@router.post("/{slug}/remove", dependencies=[Depends(verify_csrf)])
async def remove(
    request: Request, db: Db, user: Annotated[User, Depends(require_user)], slug: str
) -> Response:
    # A hidden recipe may still be in the list, so it is found by its address alone.
    mine = select(Recipe.id).where(Recipe.slug == slug)
    await db.execute(
        delete(Favorite).where(Favorite.user_id == user.id, Favorite.recipe_id.in_(mine))
    )
    await db.commit()
    form = await request.form()
    back = "/favorites" if form.get("back") == "list" else f"/recipe/{slug}/"
    return RedirectResponse(back, status.HTTP_303_SEE_OTHER)
