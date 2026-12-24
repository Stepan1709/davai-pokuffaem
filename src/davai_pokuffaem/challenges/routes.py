"""The pages of challenges and the administrator's page."""

from dataclasses import fields
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import current_user, require_admin
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.challenges import planning, service
from davai_pokuffaem.challenges.models import Challenge
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.web.pages import render

router = APIRouter()
admin_router = APIRouter(prefix="/admin/challenges", dependencies=[Depends(require_admin)])

Db = Annotated[AsyncSession, Depends(get_db)]
Viewer = Annotated[User | None, Depends(current_user)]
Admin = Annotated[User, Depends(require_admin)]
PRIVATE = {"Cache-Control": "private, no-store"}
_LISTS = ("tags", "cuisines", "dish_types")


@router.get("/challenges")
async def listing(request: Request, db: Db, viewer: Viewer) -> Response:
    viewer_id = viewer.id if viewer else None
    context: dict[str, object] = {
        "current": await service.current(db, viewer_id),
        "upcoming": await service.upcoming(db),
        "past": await service.past(db, viewer_id),
    }
    return await render(request, "challenges/list.html", context, headers=PRIVATE)


@router.get("/challenges/{challenge_id}")
async def page(request: Request, db: Db, viewer: Viewer, challenge_id: int) -> Response:
    challenge = await db.get(Challenge, challenge_id)
    if challenge is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    viewer_id = viewer.id if viewer else None
    leaders, mine = await service.standing(db, request.app.state.avatars, challenge, viewer_id)
    [shown] = await service.shown(db, [challenge], viewer_id)
    context: dict[str, object] = {
        "challenge": shown,
        "rules": await service.rules(db, challenge),
        "recipes": await service.fitting(db, challenge_id),
        "leaders": leaders,
        "people": shown.people,
        "mine": mine,
        "counted": await service.counted(db, challenge_id, viewer_id) if viewer_id else [],
    }
    return await render(request, "challenges/page.html", context, headers=PRIVATE)


async def _admin_page(
    request: Request, db: AsyncSession, draft: planning.Draft, error: str = "", code: int = 200
) -> Response:
    context: dict[str, object] = {
        "draft": draft,
        "error": error,
        "goals": planning.GOALS,
        "modes": planning.MODES,
        "badges": planning.BADGES,
        "choices": await planning.choices(db),
        "planned": await planning.planned(db),
    }
    return await render(request, "admin/challenges.html", context, code)


@admin_router.get("")
async def admin_page(request: Request, db: Db, edit: int | None = None) -> Response:
    draft = await planning.draft_of(db, edit) if edit else None
    return await _admin_page(request, db, draft or planning.Draft())


@admin_router.post("", dependencies=[Depends(verify_csrf)])
async def save(request: Request, db: Db, admin: Admin) -> Response:
    form = await request.form()
    number = str(form.get("id", ""))
    draft = planning.Draft(id=int(number) if number.isdecimal() and len(number) < 10 else None)
    for known in fields(planning.Draft):
        if known.name in _LISTS:
            setattr(draft, known.name, [str(v)[:40] for v in form.getlist(known.name)][:100])
        elif known.name != "id" and known.name in form:
            setattr(draft, known.name, str(form[known.name])[:4000])
    try:
        await planning.save(db, admin.id, draft)
    except planning.ChallengeError as error:
        await db.rollback()
        return await _admin_page(request, db, draft, str(error), 422)
    return RedirectResponse("/admin/challenges", status.HTTP_303_SEE_OTHER)


@admin_router.post("/{challenge_id}/delete", dependencies=[Depends(verify_csrf)])
async def delete(db: Db, admin: Admin, challenge_id: int) -> Response:
    await planning.remove(db, admin.id, challenge_id)
    return RedirectResponse("/admin/challenges", status.HTTP_303_SEE_OTHER)
