"""Likes and comments: one set of forms for recipes and posts."""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import current_user, require_confirmed
from davai_pokuffaem.accounts.limits import liking
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core import site_settings
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.core.limits import Rule, enforce_set
from davai_pokuffaem.moderation import reports
from davai_pokuffaem.moderation.routes import file_report
from davai_pokuffaem.talk import service
from davai_pokuffaem.talk.models import Comment
from davai_pokuffaem.web.pages import render

router = APIRouter()
WRITING = Rule("comment-user", site_settings.COMMENTS_PER_USER, window_seconds=60 * 60)

Db = Annotated[AsyncSession, Depends(get_db)]
Viewer = Annotated[User | None, Depends(current_user)]
Confirmed = Annotated[User, Depends(require_confirmed)]
PRIVATE = {"Cache-Control": "private, no-store"}
CSRF = [Depends(verify_csrf)]


def _back(target: service.Target, comment_id: int | None = None) -> Response:
    anchor = f"#comment-{comment_id}" if comment_id else "#talk"
    return RedirectResponse(target.link + anchor, status.HTTP_303_SEE_OTHER)


def _refused(error: service.TalkError) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, error.message)


async def _recipe(db: AsyncSession, slug: str, user: User | None) -> service.Target:
    found = await service.recipe(db, slug, user.id if user else None)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return found


async def _post(db: AsyncSession, post_id: int, user: User | None) -> service.Target:
    found = await service.post(db, post_id, user.id if user else None)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return found


async def _comment(db: AsyncSession, comment_id: int, user: User) -> tuple[Comment, service.Target]:
    comment = await db.get(Comment, comment_id)
    target = await service.of_comment(db, comment, user.id) if comment else None
    if comment is None or target is None or comment.hidden:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return comment, target


async def talk_of(
    request: Request, db: AsyncSession, target: service.Target, viewer: User | None
) -> dict[str, object]:
    return asdict(await service.talk(db, request.app.state.avatars, target, viewer))


@router.get("/recipe/{slug}/talk")
async def recipe_talk(request: Request, db: Db, viewer: Viewer, slug: str) -> Response:
    """Likes and comments of a recipe: personal, so apart from the shared recipe page."""
    target = await _recipe(db, slug, viewer)
    context: dict[str, object] = {
        "talk": await talk_of(request, db, target, viewer),
        "comment_reasons": reports.reasons_for(reports.COMMENT),
        "own": viewer is not None and viewer.id == target.owner_id,
    }
    return await render(request, "talk.html", context, headers=PRIVATE)


async def _write(
    request: Request, db: AsyncSession, user: User, target: service.Target
) -> Response:
    await enforce_set(request.app.state.redis, db, WRITING, str(user.id))
    form = await request.form()
    reply = str(form.get("reply_to", ""))
    try:
        comment_id = await service.write(
            db,
            user,
            target,
            str(form.get("text", "")),
            int(reply) if reply.isdigit() else None,
        )
    except service.TalkError as error:
        raise _refused(error) from None
    return _back(target, comment_id)


@router.post("/recipe/{slug}/like", dependencies=[Depends(liking)])
async def like_recipe(db: Db, user: Confirmed, slug: str) -> Response:
    target = await _recipe(db, slug, user)
    await service.like(db, user, target)
    return _back(target)


@router.post("/recipe/{slug}/unlike", dependencies=CSRF)
async def unlike_recipe(db: Db, user: Confirmed, slug: str) -> Response:
    target = await _recipe(db, slug, user)
    await service.unlike(db, user, target)
    return _back(target)


@router.post("/recipe/{slug}/comments", dependencies=CSRF)
async def comment_recipe(request: Request, db: Db, user: Confirmed, slug: str) -> Response:
    return await _write(request, db, user, await _recipe(db, slug, user))


@router.post("/recipe/{slug}/comments/{state}", dependencies=CSRF)
async def switch_recipe_comments(db: Db, user: Confirmed, slug: str, state: str) -> Response:
    """The author opens ("on") or closes ("off") the comments of a recipe."""
    target = await _recipe(db, slug, user)
    if target.owner_id != user.id or state not in ("on", "off"):
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    await service.set_comments(db, target.id, state == "on")
    return _back(target)


@router.post("/p/{post_id}/like", dependencies=[Depends(liking)])
async def like_post(db: Db, user: Confirmed, post_id: int) -> Response:
    target = await _post(db, post_id, user)
    await service.like(db, user, target)
    return _back(target)


@router.post("/p/{post_id}/unlike", dependencies=CSRF)
async def unlike_post(db: Db, user: Confirmed, post_id: int) -> Response:
    target = await _post(db, post_id, user)
    await service.unlike(db, user, target)
    return _back(target)


@router.post("/p/{post_id}/comments", dependencies=CSRF)
async def comment_post(request: Request, db: Db, user: Confirmed, post_id: int) -> Response:
    return await _write(request, db, user, await _post(db, post_id, user))


@router.post("/comments/{comment_id}/like", dependencies=[Depends(liking)])
async def like_comment(db: Db, user: Confirmed, comment_id: int) -> Response:
    comment, target = await _comment(db, comment_id, user)
    await service.like_comment(db, user, comment, target)
    return _back(target, comment_id)


@router.post("/comments/{comment_id}/unlike", dependencies=CSRF)
async def unlike_comment(db: Db, user: Confirmed, comment_id: int) -> Response:
    comment, target = await _comment(db, comment_id, user)
    await service.unlike_comment(db, user, comment)
    return _back(target, comment_id)


@router.post("/comments/{comment_id}/delete", dependencies=CSRF)
async def delete_comment(db: Db, user: Confirmed, comment_id: int) -> Response:
    comment, target = await _comment(db, comment_id, user)
    try:
        await service.remove(db, user, comment, target)
    except service.TalkError as error:
        raise HTTPException(status.HTTP_403_FORBIDDEN, error.message) from None
    return _back(target)


@router.post("/comments/{comment_id}/report", dependencies=CSRF)
async def report_comment(request: Request, db: Db, user: Confirmed, comment_id: int) -> Response:
    _, target = await _comment(db, comment_id, user)
    await file_report(request, db, user, reports.COMMENT, comment_id)
    return RedirectResponse(f"{target.link}?reported=1#talk", status.HTTP_303_SEE_OTHER)
