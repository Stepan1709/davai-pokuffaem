"""The page of the goal for the year."""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import JSONResponse, RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import require_confirmed
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.goals import service
from davai_pokuffaem.web.pages import render

router = APIRouter()
Db = Annotated[AsyncSession, Depends(get_db)]
Confirmed = Annotated[User, Depends(require_confirmed)]
PRIVATE = {"Cache-Control": "private, no-store"}
CSRF = [Depends(verify_csrf)]


@router.get("/my/goal")
async def page(request: Request, db: Db, user: Confirmed) -> Response:
    year, now = service.year_to_set(), service.today().year
    goals = await service.mine(db, user.id)
    tried = await service.counts(db, [user.id])
    context: dict[str, object] = {
        "year": year,
        "goals": [asdict(goal) for goal in goals],
        # Something to go by: the new dishes of the year before.
        "before": tried.get((user.id, year - 1), 0),
        "friends": [
            asdict(friend)
            for friend in await service.friends(db, request.app.state.avatars, user.id, year)
        ],
        "latest": [asdict(dish) for dish in await service.latest(db, user.id, now)],
        "latest_year": now,
        "saved": "saved" in request.query_params,
    }
    return await render(request, "goal.html", context, headers=PRIVATE)


@router.post("/my/goal", dependencies=CSRF)
async def put(
    db: Db,
    user: Confirmed,
    target: Annotated[str, Form()] = "",
    hidden: Annotated[str, Form()] = "",
) -> Response:
    try:
        await service.put(db, user.id, target, hidden=bool(hidden))
    except service.GoalError as error:
        return JSONResponse({"error": str(error)}, status.HTTP_422_UNPROCESSABLE_CONTENT)
    return RedirectResponse(f"{service.PAGE}?saved=1", status.HTTP_303_SEE_OTHER)


@router.post("/my/goal/drop", dependencies=CSRF)
async def drop(db: Db, user: Confirmed) -> Response:
    await service.drop(db, user.id)
    return RedirectResponse(service.PAGE, status.HTTP_303_SEE_OTHER)
