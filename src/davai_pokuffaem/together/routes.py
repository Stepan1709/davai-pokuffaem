"""«Готовим вместе»: one's streaks, invitations and what can be done with them."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import JSONResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import require_confirmed, require_user
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.streaks.weeks import ROUND
from davai_pokuffaem.together import service
from davai_pokuffaem.web.pages import render

router = APIRouter(prefix="/my/together")
Db = Annotated[AsyncSession, Depends(get_db)]
Confirmed = Annotated[User, Depends(require_confirmed)]
CSRF = [Depends(verify_csrf)]


@router.get("")
async def page(request: Request, db: Db, user: Annotated[User, Depends(require_user)]) -> Response:
    avatars = request.app.state.avatars
    incoming, outgoing = await service.invitations(db, avatars, user.id)
    context: dict[str, object] = {
        "streaks": await service.of(db, avatars, user.id),
        "incoming": incoming,
        "outgoing": outgoing,
        "friends": await service.friends(db, avatars, user.id),
        "round": ROUND,
        "confirmed": user.email_confirmed_at is not None,
    }
    return await render(
        request, "together.html", context, headers={"Cache-Control": "private, no-store"}
    )


def _refused(error: service.StreakError) -> Response:
    return JSONResponse({"error": str(error)}, status.HTTP_422_UNPROCESSABLE_CONTENT)


async def _answer(db: AsyncSession, found: bool) -> Response:
    if not found:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    await db.commit()
    return JSONResponse({"ok": True})


@router.post("/invite", dependencies=CSRF)
async def invite(db: Db, user: Confirmed, handle: Annotated[str, Form()] = "") -> Response:
    try:
        await service.invite(db, user, handle)
    except service.StreakError as error:
        await db.rollback()
        return _refused(error)
    return await _answer(db, True)


@router.post("/{streak_id}/accept", dependencies=CSRF)
async def accept(db: Db, user: Confirmed, streak_id: int) -> Response:
    try:
        return await _answer(db, await service.accept(db, user, streak_id))
    except service.StreakError as error:
        await db.rollback()
        return _refused(error)


@router.post("/{streak_id}/decline", dependencies=CSRF)
async def decline(db: Db, user: Confirmed, streak_id: int) -> Response:
    return await _answer(db, await service.decline(db, user.id, streak_id))


@router.post("/{streak_id}/end", dependencies=CSRF)
async def end(db: Db, user: Confirmed, streak_id: int) -> Response:
    return await _answer(db, await service.end(db, user.id, streak_id))


@router.post("/{streak_id}/cheer", dependencies=CSRF)
async def cheer(db: Db, user: Confirmed, streak_id: int) -> Response:
    try:
        return await _answer(db, await service.cheer(db, user, streak_id))
    except service.StreakError as error:
        await db.rollback()
        return _refused(error)


@router.post("/{streak_id}/freeze", dependencies=CSRF)
async def freeze(
    db: Db, user: Confirmed, streak_id: int, week: Annotated[str, Form()] = "this"
) -> Response:
    try:
        return await _answer(db, await service.freeze(db, user.id, streak_id, week))
    except service.StreakError as error:
        await db.rollback()
        return _refused(error)
