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
from davai_pokuffaem.people import visibility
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


async def _decide(
    db: AsyncSession, moderator: User, target_id: int, restore: bool, target_type: str = "recipe"
) -> Response:
    moderator_id = moderator.id
    if target_type not in reports.KINDS:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    try:
        await reports.decide(db, moderator_id, target_id, restore, target_type)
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


@router.post("/reports/{target_type}/{target_id}/{choice}", dependencies=[Depends(verify_csrf)])
async def decide_any(
    db: Db, moderator: Moderator, target_type: str, target_id: int, choice: str
) -> Response:
    """A post or a profile: shown again ("restore") or kept hidden ("keep")."""
    if choice not in ("restore", "keep"):
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return await _decide(db, moderator, target_id, choice == "restore", target_type)


public = APIRouter()


@public.post("/recipe/{slug}/report", dependencies=[Depends(verify_csrf)])
async def report(
    request: Request, db: Db, user: Annotated[User, Depends(require_confirmed)], slug: str
) -> Response:
    found = (
        await db.execute(
            select(Recipe.id, Recipe.visibility, Recipe.author_id).where(Recipe.slug == slug)
        )
    ).first()
    # Enough complaints hide a recipe: those who do not see it have no say.
    if found is None or not await visibility.can_see(
        db, found.visibility, found.author_id, user.id
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    await file_report(request, db, user, reports.RECIPE, found.id)
    return RedirectResponse(f"/recipe/{slug}/?reported=1", status.HTTP_303_SEE_OTHER)


async def file_report(
    request: Request, db: AsyncSession, user: User, target_type: str, target_id: int
) -> None:
    """The form of a complaint, for any kind of thing; errors become HTTP answers."""
    form = await request.form()
    reason, comment = form.get("reason"), form.get("comment")
    user_id = user.id
    try:
        await reports.file(
            db,
            target_id,
            user_id,
            reason if isinstance(reason, str) else "",
            comment if isinstance(comment, str) else "",
            target_type,
            request.app.state.avatars,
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
