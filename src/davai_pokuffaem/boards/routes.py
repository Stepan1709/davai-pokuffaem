"""Boards: the list of one's own, a board, its people, recipes and votes, and the link to join."""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import JSONResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import current_user, require_confirmed, require_user
from davai_pokuffaem.accounts.limits import liking
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.boards import service
from davai_pokuffaem.boards.models import INVITED, Board
from davai_pokuffaem.core import site_settings
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.core.limits import Rule, enforce_set
from davai_pokuffaem.people import handles
from davai_pokuffaem.web.pages import render
from davai_pokuffaem.web.plain import plain

router = APIRouter()
Db = Annotated[AsyncSession, Depends(get_db)]
Viewer = Annotated[User | None, Depends(current_user)]
SignedIn = Annotated[User, Depends(require_user)]
Confirmed = Annotated[User, Depends(require_confirmed)]
Text = Annotated[str, Form()]
CSRF = [Depends(verify_csrf)]
INVITING = Rule("board-invite", site_settings.INVITES_PER_USER, window_seconds=60 * 60)
CALLING = Rule("board-call", site_settings.INVITES_PER_PERSON, window_seconds=24 * 60 * 60)
PRIVATE = {"Cache-Control": "private, no-store"}


def _refused(error: service.BoardError) -> Response:
    return JSONResponse({"error": str(error)}, status.HTTP_422_UNPROCESSABLE_CONTENT)


async def _done(db: AsyncSession, found: bool = True, **body: object) -> Response:
    if not found:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    await db.commit()
    return JSONResponse(body or {"ok": True})


async def own_board(db: Db, user: Confirmed, board_id: int) -> Board:
    board = await service.owned(db, user.id, board_id)
    if board is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return board


Own = Annotated[Board, Depends(own_board)]


@router.get("/my/boards")
async def mine(request: Request, db: Db, user: SignedIn) -> Response:
    storage = request.app.state.avatars
    context: dict[str, object] = {
        "boards": await service.of_member(db, storage, user.id),
        "invitations": await service.of_member(db, storage, user.id, INVITED),
        "confirmed": user.email_confirmed_at is not None,
    }
    return await render(request, "boards.html", context, headers=PRIVATE)


@router.post("/my/boards", dependencies=CSRF)
async def create(db: Db, user: Confirmed, title: Text = "", slug: Text = "") -> Response:
    """A new board, with its first recipe when it is made from the page of one."""
    try:
        board = await service.create(db, user, title)
        found = not slug or await service.add(db, user, board.id, slug)
    except service.BoardError as error:
        await db.rollback()
        return _refused(error)
    return await _done(db, found, id=board.id)


@router.get("/my/boards/for/{slug}")
async def for_recipe(db: Db, user: SignedIn, slug: str) -> Response:
    return JSONResponse(
        {"boards": plain(await service.for_recipe(db, user.id, slug))}, headers=PRIVATE
    )


@router.get("/boards/join/{token}")
async def invitation(request: Request, db: Db, viewer: Viewer, token: str) -> Response:
    found = await service.by_link(db, request.app.state.avatars, token, viewer)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return await render(request, "board_join.html", asdict(found), headers=PRIVATE)


@router.post("/boards/join/{token}", dependencies=CSRF)
async def join(db: Db, user: Confirmed, token: str) -> Response:
    try:
        board_id = await service.join(db, user, token)
    except service.BoardError as error:
        await db.rollback()
        return _refused(error)
    return await _done(db, board_id is not None, id=board_id)


@router.get("/boards/{board_id}")
async def show(request: Request, db: Db, viewer: Viewer, board_id: int) -> Response:
    found = await service.show(db, request.app.state.avatars, board_id, viewer)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return await render(request, "board.html", asdict(found), headers=PRIVATE)


@router.get("/boards/{board_id}/people")
async def candidates(
    request: Request, db: Db, board: Own, q: str = "", followers: bool = False
) -> Response:
    found = await service.candidates(db, request.app.state.avatars, board, q, followers=followers)
    return JSONResponse({"people": plain(found)}, headers=PRIVATE)


@router.post("/boards/{board_id}/rename", dependencies=CSRF)
async def rename(db: Db, board: Own, title: Text = "") -> Response:
    try:
        service.rename(board, title)
    except service.BoardError as error:
        return _refused(error)
    return await _done(db)


@router.post("/boards/{board_id}/open", dependencies=CSRF)
async def open_(db: Db, board: Own, on: Text = "") -> Response:
    board.open = bool(on)
    return await _done(db)


@router.post("/boards/{board_id}/link", dependencies=CSRF)
async def link(db: Db, board: Own) -> Response:
    return await _done(db, link=service.make_link(board))


@router.post("/boards/{board_id}/unlink", dependencies=CSRF)
async def unlink(db: Db, board: Own) -> Response:
    board.token = None
    return await _done(db)


@router.post("/boards/{board_id}/delete", dependencies=CSRF)
async def delete(db: Db, board: Own, confirm: Text = "") -> Response:
    if not confirm:
        return JSONResponse(
            {"error": "Поставьте галочку, чтобы удалить доску."},
            status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    await db.delete(board)
    return await _done(db)


@router.post("/boards/{board_id}/invite", dependencies=CSRF)
async def invite(
    request: Request, db: Db, user: Confirmed, board: Own, handle: Text = ""
) -> Response:
    redis = request.app.state.redis
    await enforce_set(redis, db, INVITING, str(user.id))
    # A person is not called again and again from one board after another.
    await enforce_set(redis, db, CALLING, f"{user.id}:{handles.normalize(handle)}")
    try:
        await service.invite(db, user, board, handle)
    except service.BoardError as error:
        await db.rollback()
        return _refused(error)
    return await _done(db)


@router.post("/boards/{board_id}/members/{handle}/remove", dependencies=CSRF)
async def exclude(db: Db, board: Own, handle: str) -> Response:
    return await _done(db, await service.exclude(db, board, handle))


@router.post("/boards/{board_id}/accept", dependencies=CSRF)
async def accept(db: Db, user: Confirmed, board_id: int) -> Response:
    return await _done(db, await service.answer(db, user, board_id, accept=True))


@router.post("/boards/{board_id}/decline", dependencies=CSRF)
async def decline(db: Db, user: Confirmed, board_id: int) -> Response:
    return await _done(db, await service.answer(db, user, board_id, accept=False))


@router.post("/boards/{board_id}/leave", dependencies=CSRF)
async def leave(db: Db, user: Confirmed, board_id: int) -> Response:
    try:
        return await _done(db, await service.leave(db, user.id, board_id))
    except service.BoardError as error:
        await db.rollback()
        return _refused(error)


@router.post("/boards/{board_id}/add", dependencies=CSRF)
async def add(db: Db, user: Confirmed, board_id: int, slug: Text = "") -> Response:
    try:
        return await _done(db, await service.add(db, user, board_id, slug))
    except service.BoardError as error:
        await db.rollback()
        return _refused(error)


@router.post("/boards/{board_id}/items/{item_id}/remove", dependencies=CSRF)
async def remove(db: Db, user: Confirmed, board_id: int, item_id: int) -> Response:
    return await _done(db, await service.remove(db, user.id, board_id, item_id))


@router.post("/boards/{board_id}/items/{item_id}/vote", dependencies=[Depends(liking)])
async def vote(db: Db, user: Confirmed, board_id: int, item_id: int, on: Text = "") -> Response:
    return await _done(db, await service.vote(db, user.id, board_id, item_id, on=bool(on)))
