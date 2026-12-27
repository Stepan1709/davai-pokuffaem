"""The photos under a recipe: seen, added, liked, reported, deleted."""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import UploadFile

from davai_pokuffaem.accounts.dependencies import current_user, require_confirmed
from davai_pokuffaem.accounts.limits import liking
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.challenges import service as challenges
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.core.limits import enforce_set
from davai_pokuffaem.core.storage import StorageError
from davai_pokuffaem.moderation import reports
from davai_pokuffaem.moderation.routes import file_report
from davai_pokuffaem.posts import service as posts
from davai_pokuffaem.posts.routes import WRITING
from davai_pokuffaem.recipes import photos
from davai_pokuffaem.snaps import service
from davai_pokuffaem.snaps.models import Snap
from davai_pokuffaem.talk import service as talk
from davai_pokuffaem.web.pages import render

router = APIRouter()
Db = Annotated[AsyncSession, Depends(get_db)]
Viewer = Annotated[User | None, Depends(current_user)]
Confirmed = Annotated[User, Depends(require_confirmed)]
CSRF = [Depends(verify_csrf)]
OK = {"ok": True}


async def _recipe(db: AsyncSession, slug: str, viewer: User | None) -> talk.Target:
    found = await talk.recipe(db, slug, viewer.id if viewer else None)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return found


@router.get("/recipe/{slug}/snaps")
async def gallery(request: Request, db: Db, viewer: Viewer, slug: str, after: str = "") -> Response:
    state = request.app.state
    target = await _recipe(db, slug, viewer)
    found = await service.gallery(db, state.storage, state.avatars, target, viewer, after)
    context = {**asdict(found), "reasons": reports.reasons_for(reports.SNAP)}
    return await render(
        request, "snaps.html", context, headers={"Cache-Control": "private, no-store"}
    )


@router.post("/recipe/{slug}/snaps", dependencies=CSRF)
async def add(request: Request, db: Db, user: Confirmed, slug: str) -> Response:
    """A photo for «Я приготовил», or a post with it when it is to be in the feed as well."""
    await enforce_set(request.app.state.redis, db, WRITING, str(user.id))
    target = await _recipe(db, slug, user)
    form = await request.form()
    file, words = form.get("photo"), str(form.get("text", ""))
    data = await file.read(photos.MAX_BYTES + 1) if isinstance(file, UploadFile) else b""
    storage = request.app.state.storage
    try:
        if form.get("feed"):
            await _publish(db, request, user, slug, words, data)
        else:
            await service.add(db, storage, user, target, words, data)
    except service.SnapError as error:
        await db.rollback()
        return JSONResponse(
            {"error": str(error), "snap": True}, status.HTTP_422_UNPROCESSABLE_CONTENT
        )
    return JSONResponse(OK)


async def _publish(
    db: AsyncSession, request: Request, user: User, slug: str, words: str, data: bytes
) -> None:
    if not data:
        raise service.SnapError("Приложите фото блюда.")
    draft = posts.Draft(text=service.clean(words), recipes=[slug])
    try:
        await posts.create(db, request.app.state.storage, user, draft, [data])
    except posts.PostError as error:
        raise service.SnapError(" ".join(error.errors.values())) from None
    except StorageError:
        raise service.SnapError("Не удалось сохранить фото, попробуйте позже.") from None
    await challenges.refresh(db, user.id)


async def _snap(db: Db, user: Confirmed, snap_id: int) -> tuple[Snap, talk.Target]:
    found = await service.find(db, snap_id, user)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return found


Found = Annotated[tuple[Snap, talk.Target], Depends(_snap)]


@router.post("/snaps/{snap_id}/like", dependencies=[Depends(liking)])
async def like(db: Db, user: Confirmed, found: Found) -> Response:
    await service.like(db, user, *found)
    return JSONResponse(OK)


@router.post("/snaps/{snap_id}/unlike", dependencies=CSRF)
async def unlike(db: Db, user: Confirmed, found: Found) -> Response:
    await service.unlike(db, user, found[0])
    return JSONResponse(OK)


@router.post("/snaps/{snap_id}/report", dependencies=CSRF)
async def report(request: Request, db: Db, user: Confirmed, found: Found) -> Response:
    await file_report(request, db, user, reports.SNAP, found[0].id)
    return JSONResponse(OK)


@router.post("/snaps/{snap_id}/delete", dependencies=CSRF)
async def delete(request: Request, db: Db, user: Confirmed, snap_id: int) -> Response:
    if not await service.remove(db, request.app.state.storage, user.id, snap_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return JSONResponse(OK)
