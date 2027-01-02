"""The page of one's top and the questions that make it."""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import JSONResponse, RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import require_confirmed
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.recipes.favorites import published
from davai_pokuffaem.top import service
from davai_pokuffaem.web.pages import render

router = APIRouter(prefix="/my/top")
Db = Annotated[AsyncSession, Depends(get_db)]
Confirmed = Annotated[User, Depends(require_confirmed)]
Text = Annotated[str, Form()]
CSRF = [Depends(verify_csrf)]


@router.get("")
async def page(request: Request, db: Db, user: Confirmed) -> Response:
    state = request.app.state
    context: dict[str, object] = {
        "tops": [asdict(top) for top in await service.tops(db, user.id, user.id, whole=True)],
        "sharing": asdict(await service.sharing(db, user.id)),
        "friends": [
            asdict(one) for one in await service.friends(db, state.cache, state.avatars, user.id)
        ],
        "saved": "saved" in request.query_params,
    }
    headers = {"Cache-Control": "private, no-store"}
    return await render(request, "top.html", context, headers=headers)


@router.post("/share", dependencies=CSRF)
async def share(db: Db, user: Confirmed, top: Text = "", alike: Text = "") -> Response:
    await service.share(db, user.id, service.Sharing(bool(top), bool(alike)))
    return RedirectResponse("/my/top?saved=1", status.HTTP_303_SEE_OTHER)


@router.post("/{slug}/compare", dependencies=CSRF)
async def compare(
    db: Db,
    user: Confirmed,
    slug: str,
    better: Annotated[list[str] | None, Form()] = None,
    worse: Annotated[list[str] | None, Form()] = None,
    skip: Text = "",
) -> Response:
    """The dish is better than these and worse than those: the next question or its place."""
    recipe_id = await published(db, slug, user.id)
    answers = [(one, True) for one in better or []] + [(one, False) for one in worse or []]
    found = (
        await service.compare(db, user.id, recipe_id, answers, bool(skip)) if recipe_id else None
    )
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return JSONResponse(asdict(found))
