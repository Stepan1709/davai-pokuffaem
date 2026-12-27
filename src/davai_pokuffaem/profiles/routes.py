"""Pages of the questionnaire, the download of data and the deletion of the account."""

import json
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import FormData

from davai_pokuffaem.accounts.dependencies import require_confirmed, require_user
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.core.sessions import COOKIE_NAME, delete_user_sessions
from davai_pokuffaem.people import avatars
from davai_pokuffaem.posts.models import Post, PostPhoto
from davai_pokuffaem.profiles import account, service
from davai_pokuffaem.recipes import photos
from davai_pokuffaem.snaps import service as snaps
from davai_pokuffaem.web.pages import render

router = APIRouter(prefix="/profile")

Db = Annotated[AsyncSession, Depends(get_db)]
Confirmed = Annotated[User, Depends(require_confirmed)]
SignedIn = Annotated[User, Depends(require_user)]


def _read(form: FormData) -> service.ProfileData:
    def field(key: str) -> str:
        return str(form.get(key, ""))

    return service.ProfileData(
        goal=field("goal"),
        diet=field("diet"),
        kcal=field("kcal"),
        protein=field("protein"),
        fat=field("fat"),
        carbs=field("carbs"),
        allergies=[str(code) for code in form.getlist("allergy")],
        dislikes=field("dislikes"),
        consent="health_consent" in form,
    )


async def _page(
    request: Request,
    db: AsyncSession,
    user_id: int,
    data: service.ProfileData,
    errors: dict[str, str],
    status_code: int = 200,
) -> Response:
    context: dict[str, object] = {
        "values": data,
        "errors": errors,
        "goals": service.GOALS,
        "diets": await service.diets(db),
        "allergens": await service.allergens(db),
        "consented": await service.has_consent(db, user_id),
        "saved": "saved" in request.query_params,
        "owner": await db.get(User, user_id),
    }
    return await render(
        request, "profile.html", context, status_code, {"Cache-Control": "no-store"}
    )


@router.get("")
async def profile_page(request: Request, db: Db, user: Confirmed) -> Response:
    return await _page(request, db, user.id, await service.as_data(db, user.id), {})


@router.post("", dependencies=[Depends(verify_csrf)])
async def save_profile(request: Request, db: Db, user: Confirmed) -> Response:
    data = _read(await request.form())
    user_id = user.id
    try:
        await service.save(db, user_id, data)
    except service.ProfileError as error:
        await db.rollback()
        return await _page(request, db, user_id, data, error.errors, 422)
    return RedirectResponse("/profile?saved=1", status.HTTP_303_SEE_OTHER)


@router.post("/birthday", dependencies=[Depends(verify_csrf)])
async def save_birthday(request: Request, db: Db, user: Confirmed) -> Response:
    """Day and month only; empty fields remove the date."""
    form = await request.form()
    day, month = str(form.get("day", "")).strip(), str(form.get("month", "")).strip()
    chosen: tuple[int | None, int | None] = (None, None)
    if day or month:
        try:
            # A leap year, so that 29 February is accepted.
            date(2000, int(month), int(day))
        except ValueError as error:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Укажите настоящие день и месяц."
            ) from error
        chosen = (int(day), int(month))
    user.birth_day, user.birth_month = chosen
    await db.merge(user)
    await db.commit()
    return RedirectResponse("/profile", status.HTTP_303_SEE_OTHER)


@router.post("/revoke", dependencies=[Depends(verify_csrf)])
async def revoke(db: Db, user: Confirmed) -> Response:
    await service.revoke(db, user.id)
    return RedirectResponse("/profile", status.HTTP_303_SEE_OTHER)


@router.get("/export")
async def export(db: Db, user: SignedIn) -> Response:
    body = json.dumps(await account.export(db, user), ensure_ascii=False, indent=2)
    return Response(
        body,
        media_type="application/json; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="my-data.json"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/delete", dependencies=[Depends(verify_csrf)])
async def delete(request: Request, db: Db, user: SignedIn) -> Response:
    form = await request.form()
    if "confirm" not in form:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Подтвердите удаление.")
    user_id, avatar = user.id, user.avatar_key
    post_photos = set(
        await db.scalars(
            select(PostPhoto.key)
            .join(Post, Post.id == PostPhoto.post_id)
            .where(Post.author_id == user_id)
        )
    )
    snap_photos = await snaps.keys_of(db, user_id)
    keys = await account.delete_account(db, user_id)
    for key in post_photos | snap_photos:
        await photos.remove(request.app.state.storage, key)
    for key in await photos.unused(db, keys):
        await photos.remove(request.app.state.storage, key)
    if avatar:
        await avatars.remove(request.app.state.avatars, avatar)
    await delete_user_sessions(request.app.state.redis, user_id)
    response = RedirectResponse("/", status.HTTP_303_SEE_OTHER)
    response.delete_cookie(COOKIE_NAME, httponly=True, secure=True, samesite="lax")
    return response
