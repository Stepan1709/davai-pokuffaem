"""Recipes hidden by reports, for a moderator to decide; readers' reports."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import require_confirmed, require_moderator
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.moderation import reports
from davai_pokuffaem.recipes.models import Recipe
from davai_pokuffaem.web.pages import render

Db = Annotated[AsyncSession, Depends(get_db)]
Moderator = Annotated[User, Depends(require_moderator)]
router = APIRouter(prefix="/admin/moderation", dependencies=[Depends(require_moderator)])


@router.get("")
async def queue(request: Request, db: Db) -> Response:
    return await render(
        request,
        "moderation/queue.html",
        {
            "reported": await reports.hidden_queue(db),
        },
    )


async def _decide(db: AsyncSession, moderator: User, recipe_id: int, restore: bool) -> Response:
    moderator_id = moderator.id
    try:
        await reports.decide(db, moderator_id, recipe_id, restore)
    except reports.ReportError as error:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, error.message) from error
    return RedirectResponse("/admin/moderation", status.HTTP_303_SEE_OTHER)


@router.post("/reports/{recipe_id}/restore", dependencies=[Depends(verify_csrf)])
async def restore(db: Db, moderator: Moderator, recipe_id: int) -> Response:
    return await _decide(db, moderator, recipe_id, True)


@router.post("/reports/{recipe_id}/keep", dependencies=[Depends(verify_csrf)])
async def keep_hidden(db: Db, moderator: Moderator, recipe_id: int) -> Response:
    return await _decide(db, moderator, recipe_id, False)


public = APIRouter()


@public.post("/recipe/{slug}/report", dependencies=[Depends(verify_csrf)])
async def report(
    request: Request, db: Db, user: Annotated[User, Depends(require_confirmed)], slug: str
) -> Response:
    recipe_id = await db.scalar(select(Recipe.id).where(Recipe.slug == slug))
    if recipe_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    form = await request.form()
    reason, comment = form.get("reason"), form.get("comment")
    user_id = user.id
    try:
        await reports.file(
            db,
            recipe_id,
            user_id,
            reason if isinstance(reason, str) else "",
            comment if isinstance(comment, str) else "",
        )
    except reports.ReportError as error:
        await db.rollback()
        if error.forbidden:
            code = status.HTTP_403_FORBIDDEN
        elif error.conflict:
            code = status.HTTP_409_CONFLICT
        else:
            code = status.HTTP_422_UNPROCESSABLE_CONTENT
        raise HTTPException(code, error.message) from error
    return RedirectResponse(f"/recipe/{slug}/?reported=1", status.HTTP_303_SEE_OTHER)
