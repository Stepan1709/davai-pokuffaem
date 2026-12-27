"""The shopping list of a board: everyone on it sees and changes the same one."""

import re
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import JSONResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import require_confirmed
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.boards import service as boards
from davai_pokuffaem.boards.models import Board
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.shopping import service
from davai_pokuffaem.shopping.routes import refused
from davai_pokuffaem.shopping.service import Whose
from davai_pokuffaem.web.pages import render

router = APIRouter(prefix="/boards/{board_id}/shopping")
Db = Annotated[AsyncSession, Depends(get_db)]
Confirmed = Annotated[User, Depends(require_confirmed)]
Text = Annotated[str, Form()]
CSRF = [Depends(verify_csrf)]


async def _list(db: Db, user: Confirmed, board_id: int) -> Whose:
    if not await boards.is_member(db, board_id, user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return Whose(board_id=board_id)


Shared = Annotated[Whose, Depends(_list)]


async def _done(db: AsyncSession) -> Response:
    await db.commit()
    return JSONResponse({"ok": True})


@router.get("")
async def page(request: Request, db: Db, user: Confirmed, whose: Shared, board_id: int) -> Response:
    context: dict[str, object] = {
        "id": board_id,
        "title": await db.scalar(select(Board.title).where(Board.id == board_id)),
        "shopping": await service.of(db, whose, user.id),
        "missing": len(await boards.to_collect(db, board_id, user.id)),
    }
    return await render(
        request, "board_shopping.html", context, headers={"Cache-Control": "private, no-store"}
    )


@router.post("/collect", dependencies=CSRF)
async def collect(
    db: Db, user: Confirmed, whose: Shared, board_id: int, servings: Text = ""
) -> Response:
    """The dishes that are not in the list yet; those collected before stay as they are."""
    wanted = int(servings) if re.fullmatch(r"[0-9]{1,4}", servings) else None
    # Two people may press at once: the second sees what the first has collected.
    await service.lock(db, whose)
    try:
        for recipe_id in await boards.to_collect(db, board_id, user.id):
            await service.add_recipe(db, whose, recipe_id, wanted)
    except service.ShoppingError as error:
        await db.rollback()
        return refused(error)
    return await _done(db)


@router.post("/own", dependencies=CSRF)
async def add_own(db: Db, whose: Shared, name: Text = "") -> Response:
    try:
        await service.add_own(db, whose, name)
    except service.ShoppingError as error:
        await db.rollback()
        return refused(error)
    return await _done(db)


@router.post("/mark", dependencies=CSRF)
async def mark(db: Db, whose: Shared, key: Text = "", bought: Text = "") -> Response:
    try:
        await service.mark(db, whose, key, bought == "1")
    except service.ShoppingError as error:
        return refused(error)
    return await _done(db)


@router.post("/drop", dependencies=CSRF)
async def drop(db: Db, whose: Shared, key: Text = "", bought: Text = "") -> Response:
    try:
        await service.drop(db, whose, key, bought == "1")
    except service.ShoppingError as error:
        return refused(error)
    return await _done(db)


@router.post("/clear", dependencies=CSRF)
async def clear(db: Db, whose: Shared, what: Text = "bought") -> Response:
    await service.clear(db, whose, everything=what == "all")
    return await _done(db)


@router.post("/remove", dependencies=CSRF)
async def remove(db: Db, whose: Shared, slug: Text = "") -> Response:
    await service.remove_recipe(db, whose, slug)
    return await _done(db)
