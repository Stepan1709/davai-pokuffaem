"""The page of the plan of a week and everything done on it."""

from collections.abc import Awaitable
from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import JSONResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import require_confirmed
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.plans import service
from davai_pokuffaem.shopping.service import ShoppingError
from davai_pokuffaem.streaks.weeks import WEEK
from davai_pokuffaem.web.pages import render

router = APIRouter(prefix="/my/plan")
Db = Annotated[AsyncSession, Depends(get_db)]
Confirmed = Annotated[User, Depends(require_confirmed)]
Text = Annotated[str, Form()]
CSRF = [Depends(verify_csrf)]
PRIVATE = {"Cache-Control": "private, no-store"}


@router.get("")
async def page(request: Request, db: Db, user: Confirmed, week: str = "") -> Response:
    start, now = service.week_of(week), service.this_week()
    found = await service.week(db, request.app.state.cache, user.id, start)
    context: dict[str, object] = {
        **asdict(found),
        "today": service.today(),
        "this_week": now,
        "first_week": now - service.WEEKS_BACK * WEEK,
        "last_week": now + WEEK,
    }
    return await render(request, "plan.html", context, headers=PRIVATE)


@router.get("/days/{slug}")
async def days(db: Db, user: Confirmed, slug: str) -> Response:
    found = await service.choices(db, user.id, slug)
    return JSONResponse(
        {"days": [{**asdict(one), "day": one.day.isoformat()} for one in found]}, headers=PRIVATE
    )


async def _count(db: AsyncSession, key: str, action: Awaitable[int]) -> Response:
    try:
        return JSONResponse({key: await action})
    except (service.PlanError, ShoppingError) as error:
        await db.rollback()
        return _refused(str(error))


def _refused(message: str) -> Response:
    return JSONResponse({"error": message}, status.HTTP_422_UNPROCESSABLE_CONTENT)


async def _done(db: AsyncSession, action: Awaitable[bool | None]) -> Response:
    try:
        if await action is False:
            raise HTTPException(status.HTTP_404_NOT_FOUND)
    except service.PlanError as error:
        await db.rollback()
        return _refused(str(error))
    return JSONResponse({"ok": True})


@router.post("/add", dependencies=CSRF)
async def add(
    db: Db, user: Confirmed, slug: Text = "", day: Text = "", servings: Text = ""
) -> Response:
    return await _done(db, service.add(db, user.id, slug, day, servings))


@router.post("/dishes/{dish_id}/edit", dependencies=CSRF)
async def edit(
    db: Db, user: Confirmed, dish_id: int, day: Text = "", servings: Text = ""
) -> Response:
    return await _done(db, service.edit(db, user.id, dish_id, day, servings))


@router.post("/dishes/{dish_id}/remove", dependencies=CSRF)
async def remove(db: Db, user: Confirmed, dish_id: int) -> Response:
    return await _done(db, service.remove(db, user.id, dish_id))


@router.post("/copy", dependencies=CSRF)
async def copy(request: Request, db: Db, user: Confirmed, week: Text = "") -> Response:
    start = service.week_of(week)
    return await _count(db, "copied", service.copy(db, request.app.state.cache, user.id, start))


@router.post("/fill", dependencies=CSRF)
async def fill(request: Request, db: Db, user: Confirmed, week: Text = "") -> Response:
    start = service.week_of(week)
    return await _count(db, "filled", service.fill(db, request.app.state.cache, user.id, start))


@router.post("/collect", dependencies=CSRF)
async def collect(request: Request, db: Db, user: Confirmed, week: Text = "") -> Response:
    start = service.week_of(week)
    return await _count(
        db, "collected", service.collect(db, request.app.state.cache, user.id, start)
    )
