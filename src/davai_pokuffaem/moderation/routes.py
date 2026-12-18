"""The queue of recipes that wait for a person."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import require_moderator
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.moderation import service
from davai_pokuffaem.recipes import page, words
from davai_pokuffaem.recipes.models import SUBMITTED, RecipeRevision
from davai_pokuffaem.web.templating import render

Db = Annotated[AsyncSession, Depends(get_db)]
Moderator = Annotated[User, Depends(require_moderator)]
router = APIRouter(prefix="/admin/moderation", dependencies=[Depends(require_moderator)])

VERDICTS = {
    None: "",
    "clean": "ИИ: чисто",
    "doubtful": "ИИ: сомнительно",
    "rejected": "ИИ: отклонил",
    "unavailable": "ИИ недоступен",
}


async def _waiting(db: AsyncSession, revision_id: int) -> RecipeRevision:
    revision = await db.scalar(
        select(RecipeRevision).where(
            RecipeRevision.id == revision_id,
            RecipeRevision.status == SUBMITTED,
            RecipeRevision.to_human.is_(True),
        )
    )
    if revision is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return revision


@router.get("", response_class=HTMLResponse)
async def queue(request: Request, db: Db) -> Response:
    return await render(
        request, "moderation/queue.html", {"rows": await service.waiting(db), "verdicts": VERDICTS}
    )


async def _review(
    request: Request, db: AsyncSession, revision_id: int, error: str = "", status_code: int = 200
) -> Response:
    waiting = await _waiting(db, revision_id)
    from davai_pokuffaem.recipes import service as recipes

    revision = await recipes.load_revision(db, waiting.id)
    assert revision is not None  # noqa: S101 - just found
    context: dict[str, object] = {
        "recipe": await page.build(db, revision, request.app.state.storage),
        "revision_id": revision_id,
        "verdict": VERDICTS.get(revision.ai_verdict, ""),
        "typos": revision.typos,
        "labels": words.texts(revision),
        "error": error,
    }
    return await render(request, "moderation/review.html", context, status_code)


@router.get("/{revision_id}", response_class=HTMLResponse)
async def review(request: Request, db: Db, revision_id: int) -> Response:
    return await _review(request, db, revision_id)


@router.post("/{revision_id}/publish", dependencies=[Depends(verify_csrf)])
async def publish(db: Db, moderator: Moderator, revision_id: int) -> Response:
    moderator_id = moderator.id
    try:
        await service.approve(db, moderator_id, revision_id)
    except service.DecisionError as error:
        await db.rollback()
        code = status.HTTP_409_CONFLICT if error.conflict else status.HTTP_404_NOT_FOUND
        raise HTTPException(code, error.message) from error
    return RedirectResponse("/admin/moderation", status.HTTP_303_SEE_OTHER)


@router.post("/{revision_id}/return", dependencies=[Depends(verify_csrf)])
async def send_back(request: Request, db: Db, moderator: Moderator, revision_id: int) -> Response:
    form = await request.form()
    reason = form.get("reason")
    moderator_id = moderator.id
    try:
        await service.send_back(
            db, moderator_id, revision_id, reason if isinstance(reason, str) else ""
        )
    except service.DecisionError as error:
        await db.rollback()
        if error.conflict:
            raise HTTPException(status.HTTP_409_CONFLICT, error.message) from error
        return await _review(request, db, revision_id, error.message, 422)
    return RedirectResponse("/admin/moderation", status.HTTP_303_SEE_OTHER)
