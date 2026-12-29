"""The year of the signed-in person, and the same story by a link."""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import JSONResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import require_user
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.goals import service as goals
from davai_pokuffaem.people import service as people
from davai_pokuffaem.web.pages import render
from davai_pokuffaem.year import service

router = APIRouter()
Db = Annotated[AsyncSession, Depends(get_db)]
SignedIn = Annotated[User, Depends(require_user)]
# A link that was taken back must stop working at once.
PRIVATE = {"Cache-Control": "private, no-store"}


def _there(user: User, year: int) -> int:
    if year not in service.years(user):
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return year


@router.get("/my/year")
async def mine(request: Request, db: Db, user: SignedIn, year: int | None = None) -> Response:
    years = service.years(user)
    if not years:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    chosen = _there(user, year if year is not None else years[0])
    found = await service.summary(db, request.app.state.storage, user, chosen, own=True)
    context: dict[str, object] = {
        "year": chosen,
        "years": years,
        "person": people.face(user, request.app.state.avatars),
        "summary": {
            **asdict(found),
            "ideas": [] if found.full else await service.ideas(db, user),
        },
        "shared": await service.shared(db, user.id, chosen),
        "goal_year": goals.year_to_set(),
    }
    return await render(request, "year.html", context, headers=PRIVATE)


@router.post("/my/year/share", dependencies=[Depends(verify_csrf)])
async def share(db: Db, user: SignedIn, year: Annotated[int, Form()]) -> Response:
    token = await service.share(db, user.id, _there(user, year))
    await db.commit()
    return JSONResponse({"shared": token})


@router.post("/my/year/unshare", dependencies=[Depends(verify_csrf)])
async def unshare(db: Db, user: SignedIn, year: Annotated[int, Form()]) -> Response:
    await service.unshare(db, user.id, _there(user, year))
    await db.commit()
    return JSONResponse({"shared": None})


@router.get("/year/{token}")
async def by_link(request: Request, db: Db, token: str) -> Response:
    found = await service.by_token(db, token)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    person, year = found
    context: dict[str, object] = {
        "year": year,
        "person": people.face(person, request.app.state.avatars),
        "summary": await service.summary(db, request.app.state.storage, person, year, own=False),
    }
    return await render(request, "shared_year.html", context, headers=PRIVATE)
