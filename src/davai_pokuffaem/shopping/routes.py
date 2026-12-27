"""The shopping list: its owner alone sees and changes it."""

import re
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import JSONResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import require_confirmed, require_user
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.recipes.favorites import published
from davai_pokuffaem.shopping import service
from davai_pokuffaem.shopping.service import Whose
from davai_pokuffaem.web.pages import render

router = APIRouter(prefix="/my/shopping")
Db = Annotated[AsyncSession, Depends(get_db)]
SignedIn = Annotated[User, Depends(require_user)]
Confirmed = Annotated[User, Depends(require_confirmed)]
Text = Annotated[str, Form()]
CSRF = [Depends(verify_csrf)]


def refused(error: service.ShoppingError) -> Response:
    # The mark tells the page of a recipe where to show it.
    return JSONResponse(
        {"error": str(error), "shopping": True}, status.HTTP_422_UNPROCESSABLE_CONTENT
    )


def _done() -> Response:
    return JSONResponse({"ok": True})


@router.get("")
async def page(request: Request, db: Db, user: SignedIn) -> Response:
    context: dict[str, object] = {
        "shopping": await service.of(db, Whose(user.id), user.id),
        "confirmed": user.email_confirmed_at is not None,
    }
    return await render(
        request, "shopping.html", context, headers={"Cache-Control": "private, no-store"}
    )


@router.post("/recipe/{slug}/add", dependencies=CSRF)
async def add_recipe(db: Db, user: Confirmed, slug: str, servings: Text = "") -> Response:
    recipe_id = await published(db, slug, user.id)
    if recipe_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    wanted = int(servings) if re.fullmatch(r"[0-9]{1,4}", servings) else None
    try:
        await service.add_recipe(db, Whose(user.id), recipe_id, wanted)
    except service.ShoppingError as error:
        await db.rollback()
        return refused(error)
    await db.commit()
    return _done()


@router.post("/recipe/{slug}/remove", dependencies=CSRF)
async def remove_recipe(db: Db, user: SignedIn, slug: str) -> Response:
    await service.remove_recipe(db, Whose(user.id), slug)
    await db.commit()
    return _done()


@router.post("/own", dependencies=CSRF)
async def add_own(db: Db, user: Confirmed, name: Text = "") -> Response:
    try:
        await service.add_own(db, Whose(user.id), name)
    except service.ShoppingError as error:
        await db.rollback()
        return refused(error)
    await db.commit()
    return _done()


@router.post("/mark", dependencies=CSRF)
async def mark(db: Db, user: SignedIn, key: Text = "", bought: Text = "") -> Response:
    try:
        await service.mark(db, Whose(user.id), key, bought == "1")
    except service.ShoppingError as error:
        return refused(error)
    await db.commit()
    return _done()


@router.post("/drop", dependencies=CSRF)
async def drop(db: Db, user: SignedIn, key: Text = "", bought: Text = "") -> Response:
    try:
        await service.drop(db, Whose(user.id), key, bought == "1")
    except service.ShoppingError as error:
        return refused(error)
    await db.commit()
    return _done()


@router.post("/clear", dependencies=CSRF)
async def clear(db: Db, user: SignedIn, what: Text = "bought") -> Response:
    await service.clear(db, Whose(user.id), everything=what == "all")
    await db.commit()
    return _done()
