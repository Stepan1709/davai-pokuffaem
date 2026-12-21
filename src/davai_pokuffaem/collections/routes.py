"""The home page, the week, the sets and the editor's page."""

from dataclasses import asdict, fields
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import require_editor, viewing_user
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.collections import build, service
from davai_pokuffaem.core import cache
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.profiles import service as profiles
from davai_pokuffaem.web.templating import render

router = APIRouter()
admin_router = APIRouter(prefix="/admin/collections", dependencies=[Depends(require_editor)])

Db = Annotated[AsyncSession, Depends(get_db)]
Viewer = Annotated[User | None, Depends(viewing_user)]
Editor = Annotated[User, Depends(require_editor)]

_VIEWS = cache.adapter(list[service.View])


async def _shared(request: Request, db: AsyncSession, page: str, today: date) -> list[service.View]:
    """The sets as a guest sees them, shared between visitors."""
    versions = await cache.versions(db)
    stamp = f"{versions[cache.LISTS]}.{versions[cache.DIRECTORY]}.{versions[cache.COLLECTIONS]}"
    load = service.home if page == "home" else service.week
    return await cache.cached(
        request.app.state.redis,
        _VIEWS,
        f"collections:{page}:{stamp}:{today}",
        lambda: load(db, today),
    )


async def _fit(
    db: AsyncSession, viewer: User | None, views: list[service.View]
) -> list[service.View]:
    """Replace what does not suit a signed-in user; such an answer is theirs alone."""
    if viewer is not None and (own := await profiles.exclusions(db, viewer.id)):
        return [await service.personalise(db, view, own, build.today()) for view in views]
    return views


async def _show(
    request: Request,
    db: AsyncSession,
    viewer: User | None,
    template: str,
    views: list[service.View],
    context: dict[str, object],
) -> Response:
    """Fit the sets to the signed-in user; such a page is theirs alone."""
    views = await _fit(db, viewer, views)
    headers = {"Cache-Control": "private, no-store"} if viewer is not None else None
    context |= {"views": views, "slots": build.SLOTS, "today": build.today()}
    return await render(request, template, context, headers=headers)


@router.get("/api/home")
async def home(request: Request, db: Db, viewer: Viewer) -> Response:
    today = build.today()
    views = list(await _shared(request, db, "home", today))
    if viewer is not None and build.is_birthday(viewer.birth_day, viewer.birth_month, today):
        views.insert(0, await service.birthday(db, today))
    views = await _fit(db, viewer, views)
    headers = {"Cache-Control": "private, no-store"} if viewer is not None else None
    body = {"views": views, "slots": build.SLOTS, "today": today}
    return JSONResponse(jsonable_encoder(body), headers=headers)


@router.get("/collections", response_class=HTMLResponse)
async def listing(request: Request, db: Db) -> Response:
    context: dict[str, object] = {"collections": await service.specials(db, build.today())}
    return await render(request, "collections/list.html", context)


@router.get("/collections/week", response_class=HTMLResponse)
async def week(request: Request, db: Db, viewer: Viewer) -> Response:
    views = await _shared(request, db, "week", build.today())
    return await _show(request, db, viewer, "collections/view.html", views, {"heading": "Неделя"})


@router.get("/collections/birthday", response_class=HTMLResponse)
async def birthday(request: Request, db: Db, viewer: Viewer) -> Response:
    if viewer is None or viewer.birth_day is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    views = [await service.birthday(db, build.today())]
    return await _show(
        request, db, viewer, "collections/view.html", views, {"heading": "Ко дню рождения"}
    )


@router.get("/collections/{collection_id}", response_class=HTMLResponse)
async def show(request: Request, db: Db, viewer: Viewer, collection_id: int) -> Response:
    view = await service.one(db, collection_id, build.today())
    if view is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return await _show(
        request, db, viewer, "collections/view.html", [view], {"heading": "Подборка"}
    )


async def _editor_page(
    request: Request,
    db: AsyncSession,
    draft: service.Draft,
    error: str = "",
    status_code: int = 200,
) -> Response:
    context: dict[str, object] = {
        "draft": draft,
        "error": error,
        "kinds": service.KINDS,
        "slots": build.SLOTS,
        "collections": await service.planned(db, build.today()),
        "recipes": await service.titles(db),
    }
    return await render(request, "collections/admin.html", context, status_code)


@admin_router.get("", response_class=HTMLResponse)
async def editor_page(request: Request, db: Db, edit: int | None = None) -> Response:
    draft = await service.draft_of(db, edit) if edit else None
    return await _editor_page(request, db, draft or service.Draft())


@admin_router.post("", dependencies=[Depends(verify_csrf)])
async def save(request: Request, db: Db, editor: Editor) -> Response:
    form = await request.form()
    values = {
        f.name: str(form.get(f.name, ""))[:2000] for f in fields(service.Draft) if f.name != "id"
    }
    number = str(form.get("id", ""))
    draft = service.Draft(**values, id=int(number) if number.isdecimal() else None)
    editor_id = editor.id
    try:
        await service.save(db, editor_id, draft)
    except service.CollectionError as error:
        await db.rollback()
        return await _editor_page(request, db, service.Draft(**asdict(draft)), error.message, 422)
    return RedirectResponse("/admin/collections", status.HTTP_303_SEE_OTHER)


@admin_router.get("/{collection_id}/preview", response_class=HTMLResponse)
async def preview(request: Request, db: Db, collection_id: int) -> Response:
    view = await service.one(db, collection_id, None)
    if view is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return await _show(
        request, db, None, "collections/view.html", [view], {"heading": "Предпросмотр"}
    )


@admin_router.post("/{collection_id}/delete", dependencies=[Depends(verify_csrf)])
async def delete(db: Db, editor: Editor, collection_id: int) -> Response:
    await service.remove(db, editor.id, collection_id)
    return RedirectResponse("/admin/collections", status.HTTP_303_SEE_OTHER)
