"""Pages of people: a profile, the settings of one's own and the search for people."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import UploadFile

from davai_pokuffaem.accounts.dependencies import current_user, require_user
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.catalog import search
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.core.storage import StorageError
from davai_pokuffaem.people import avatars, service
from davai_pokuffaem.recipes.photos import PhotoError
from davai_pokuffaem.web.pages import render

router = APIRouter()

Db = Annotated[AsyncSession, Depends(get_db)]
Viewer = Annotated[User | None, Depends(current_user)]
SignedIn = Annotated[User, Depends(require_user)]
PRIVATE = {"Cache-Control": "private, no-store"}


@router.get("/u/{handle}")
async def profile(request: Request, db: Db, viewer: Viewer, handle: str) -> Response:
    person = await service.by_handle(db, handle)
    if person is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    storage = request.app.state.avatars
    result = await search.run(
        db,
        search.Query(
            author_id=person.id, show_all=True, cursor=request.query_params.get("cursor", "")
        ),
        viewer.id if viewer else None,
    )
    context: dict[str, object] = {
        "person": service.face(person, storage),
        "bio": person.bio or "",
        "closed": person.closed,
        "recipe_count": await service.recipe_count(db, person.id),
        "cards": result.cards,
        "next_cursor": result.next_cursor,
        "own": viewer is not None and viewer.id == person.id,
    }
    return await render(request, "person.html", context, headers=PRIVATE)


@router.get("/people")
async def people(request: Request, db: Db, q: str = "") -> Response:
    found = await service.search(db, request.app.state.avatars, q)
    return await render(request, "people.html", {"q": q, "people": found}, headers=PRIVATE)


async def _settings_page(
    request: Request,
    user: User,
    values: service.ProfileForm,
    errors: dict[str, str],
    status_code: int = 200,
) -> Response:
    context: dict[str, object] = {
        "values": values,
        "errors": errors,
        "face": service.face(user, request.app.state.avatars),
        "pictures": service.DEFAULT_AVATARS,
        "saved": "saved" in request.query_params,
    }
    return await render(request, "settings.html", context, status_code, PRIVATE)


@router.get("/settings")
async def settings_page(request: Request, user: SignedIn) -> Response:
    return await _settings_page(request, user, service.form_of(user), {})


@router.post("/settings", dependencies=[Depends(verify_csrf)])
async def save_settings(request: Request, db: Db, user: SignedIn) -> Response:
    form = await request.form()
    values = service.ProfileForm(
        handle=str(form.get("handle", "")),
        display_name=str(form.get("display_name", "")),
        bio=str(form.get("bio", "")),
        closed="closed" in form,
        default_avatar=str(form.get("default_avatar", "")),
    )
    try:
        await service.save(db, user, values)
    except service.ProfileError as error:
        # Nothing was changed: the form is checked before the account is touched.
        return await _settings_page(request, user, values, error.errors, 422)
    return RedirectResponse("/settings?saved=1", status.HTTP_303_SEE_OTHER)


@router.post("/settings/avatar", dependencies=[Depends(verify_csrf)])
async def upload_avatar(request: Request, db: Db, user: SignedIn) -> Response:
    form = await request.form()
    upload = form.get("avatar")
    if not isinstance(upload, UploadFile) or not upload.filename:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Выберите картинку.")
    data = await upload.read(avatars.MAX_BYTES + 1)
    try:
        await service.set_avatar(db, request.app.state.avatars, user, data)
    except PhotoError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from None
    except StorageError:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Не удалось сохранить картинку, попробуйте позже."
        ) from None
    return RedirectResponse("/settings?saved=1", status.HTTP_303_SEE_OTHER)


@router.post("/settings/avatar/delete", dependencies=[Depends(verify_csrf)])
async def delete_avatar(request: Request, db: Db, user: SignedIn) -> Response:
    await service.drop_avatar(db, request.app.state.avatars, user)
    return RedirectResponse("/settings?saved=1", status.HTTP_303_SEE_OTHER)
