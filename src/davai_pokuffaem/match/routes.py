"""The page of one's taste."""

import re
from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import FormData

from davai_pokuffaem.accounts.dependencies import require_confirmed
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.match import service
from davai_pokuffaem.web.pages import render

router = APIRouter()
Db = Annotated[AsyncSession, Depends(get_db)]
Confirmed = Annotated[User, Depends(require_confirmed)]
PRIVATE = {"Cache-Control": "private, no-store"}
_KEY = re.compile(r"(cuisine|kind)_([0-9]{1,9})")


@router.get("/my/taste")
async def page(request: Request, db: Db, user: Confirmed) -> Response:
    found = await service.page(db, request.app.state.cache, user.id)
    context: dict[str, object] = {
        **asdict(found),
        "errors": {},
        "saved": "saved" in request.query_params,
    }
    return await render(request, "taste.html", context, headers=PRIVATE)


def _names(form: FormData, key: str) -> list[str]:
    parts = re.split(r"[\n;]", str(form.get(key, ""))[:6000])
    return [name for part in parts if (name := part.strip())]


@router.post("/my/taste", dependencies=[Depends(verify_csrf)])
async def save(request: Request, db: Db, user: Confirmed) -> Response:
    form = await request.form()
    marks: dict[str, dict[int, int]] = {"cuisine": {}, "kind": {}}
    for key, value in form.items():
        if (found := _KEY.fullmatch(key)) and value in ("1", "-1"):
            marks[found[1]][int(found[2])] = int(str(value))
    likes, dislikes = _names(form, "likes"), _names(form, "dislikes")
    try:
        await service.save(db, user.id, marks["cuisine"], marks["kind"], likes, dislikes)
    except service.TasteError as error:
        return await render(request, "taste.html", {"errors": error.errors}, 422, headers=PRIVATE)
    return RedirectResponse("/my/taste?saved=1", status.HTTP_303_SEE_OTHER)
