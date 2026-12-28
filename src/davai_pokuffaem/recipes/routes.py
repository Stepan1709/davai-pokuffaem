"""Pages of recipes: the public one and the author's editor."""

import re
from dataclasses import asdict, dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse, Response
from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import FormData, UploadFile

from davai_pokuffaem.accounts.dependencies import require_admin, require_confirmed, viewing_user
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.accounts.roles import ADMIN, MODERATOR
from davai_pokuffaem.core import cache, notifications, site_settings
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.core.limits import Rule, enforce, enforce_set
from davai_pokuffaem.core.storage import Storage, StorageError
from davai_pokuffaem.ingredients.models import Unit
from davai_pokuffaem.match import service as match
from davai_pokuffaem.moderation import reports as moderation_reports
from davai_pokuffaem.moderation import service as moderation
from davai_pokuffaem.people import service as people
from davai_pokuffaem.people import visibility
from davai_pokuffaem.profiles import service as profiles
from davai_pokuffaem.profiles import warnings
from davai_pokuffaem.recipes import (
    cooked,
    dictionaries,
    favorites,
    page,
    photos,
    service,
    substitutions,
    variants,
)
from davai_pokuffaem.recipes.models import Recipe, RecipeRevision
from davai_pokuffaem.recipes.slug import PATTERN
from davai_pokuffaem.shopping import service as shopping
from davai_pokuffaem.web.pages import render

UPLOADS = Rule("recipe-photo-user", site_settings.PHOTOS_PER_USER, window_seconds=60 * 60)
CREATIONS = Rule("recipe-user", site_settings.RECIPES_PER_USER, window_seconds=60 * 60)
ROW_LIMIT = 100

router = APIRouter(prefix="/my/recipes", dependencies=[Depends(require_confirmed)])
public = APIRouter()
_PAGE: TypeAdapter[page.Page | None] = TypeAdapter(page.Page | None)
admin_router = APIRouter(prefix="/admin/dictionaries", dependencies=[Depends(require_admin)])

Db = Annotated[AsyncSession, Depends(get_db)]
Author = Annotated[User, Depends(require_confirmed)]


def _field(form: FormData, key: str) -> str:
    return str(form.get(key, ""))


def _count(form: FormData, key: str) -> int:
    value = _field(form, key)
    return min(int(value), ROW_LIMIT) if value.isascii() and value.isdecimal() else 0


def _read(form: FormData) -> service.RecipeData:
    lines = []
    for i in range(_count(form, "ing_count")):
        subs = {}
        for kind in variants.KINDS:
            prefix = f"sub_{i}_{kind}"
            unit = _field(form, f"{prefix}_unit")
            subs[kind] = substitutions.SubData(
                name=_field(form, f"{prefix}_name"),
                quantity=_field(form, f"{prefix}_qty"),
                unit_id=int(unit)
                if unit.isascii() and unit.isdecimal() and len(unit) < 9
                else None,
                remove=f"{prefix}_remove" in form,
                ok=f"{prefix}_ok" in form,
            )
        unit = _field(form, f"ing_unit_{i}")
        lines.append(
            service.LineData(
                name=_field(form, f"ing_name_{i}"),
                quantity=_field(form, f"ing_qty_{i}"),
                unit_id=int(unit)
                if unit.isascii() and unit.isdecimal() and len(unit) < 9
                else None,
                group=_field(form, f"ing_group_{i}"),
                optional=f"ing_optional_{i}" in form,
                key=_field(form, f"ing_key_{i}"),
                subs=subs,
            )
        )
    steps = [
        service.StepData(
            _field(form, f"step_text_{i}"),
            _field(form, f"step_minutes_{i}"),
            "" if f"step_photo_drop_{i}" in form else _field(form, f"step_photo_key_{i}"),
            _field(form, f"step_seconds_{i}"),
        )
        for i in range(_count(form, "step_count"))
    ]
    return service.RecipeData(
        title=_field(form, "title"),
        description=_field(form, "description"),
        cuisine=_field(form, "cuisine"),
        dish_type=_field(form, "dish_type"),
        difficulty=_field(form, "difficulty"),
        servings=_field(form, "servings"),
        active_minutes=_field(form, "active_minutes"),
        total_minutes=_field(form, "total_minutes"),
        finished_weight=_field(form, "finished_weight"),
        lines=lines,
        steps=steps,
        photos=[str(key) for key in form.getlist("photo_keep")],
    )


def _file(form: FormData, key: str) -> UploadFile | None:
    """The file chosen in a form field; None when nothing was chosen."""
    item = form.get(key)
    return item if isinstance(item, UploadFile) and item.filename else None


async def _read_file(upload: UploadFile) -> bytes:
    # One byte over the limit is enough to know that it is too big.
    return await upload.read(photos.MAX_BYTES + 1)


async def _too_many(
    request: Request, db: AsyncSession, author_id: int, form: FormData
) -> dict[str, str]:
    """Photos over the limit of an hour are an error of the form, so that its text is kept."""
    try:
        for _, item in form.multi_items():
            if isinstance(item, UploadFile) and item.filename:
                await enforce_set(request.app.state.redis, db, UPLOADS, str(author_id))
    except HTTPException:
        return {"photos": "Слишком много фото за час. Сохраните рецепт без новых, их можно позже."}
    return {}


async def _uploads(form: FormData, storage: Storage, data: service.RecipeData) -> dict[str, str]:
    """Store the photos chosen in the form and put their keys into the data.

    Returns the problems found: a file that is not a photo is an error of the author, a storage
    that does not answer raises StorageError.
    """
    errors: dict[str, str] = {}
    chosen = [f for f in form.getlist("photo_new") if isinstance(f, UploadFile) and f.filename]
    if len(data.photos) + len(chosen) > service.MAX_PHOTOS:
        errors["photos"] = f"Фото блюда: не больше {service.MAX_PHOTOS}."
        chosen = []
    targets: list[tuple[str, UploadFile]] = [("photos", f) for f in chosen]
    for i in range(len(data.steps)):
        if upload := _file(form, f"step_photo_new_{i}"):
            targets.append((f"photo_step_{i}", upload))
    for where, upload in targets:
        try:
            stored = await photos.store(storage, await _read_file(upload))
        except photos.PhotoError as error:
            errors[where] = f"{upload.filename}: {error}"
            continue
        data.fresh[stored.key] = (stored.width, stored.height)
        if where == "photos":
            data.photos.append(stored.key)
        else:
            data.steps[int(where.removeprefix("photo_step_"))].photo_key = stored.key
    return errors


@dataclass(frozen=True)
class Hints:
    """What the editor shows besides the form; read before a rollback expires the revision."""

    note: str | None
    typos: list[dict[str, str]]

    @classmethod
    def of(cls, revision: RecipeRevision) -> Hints:
        return cls(revision.note, list(revision.typos))


def _by_field(typos: list[dict[str, str]]) -> dict[str, list[dict[str, str]]]:
    grouped: dict[str, list[dict[str, str]]] = {}
    for typo in typos:
        grouped.setdefault(typo["field"], []).append(typo)
    return grouped


async def _editor(
    request: Request,
    db: AsyncSession,
    recipe_id: int,
    hints: Hints,
    data: service.RecipeData,
    errors: dict[str, str],
    user_id: int,
    status_code: int = 200,
) -> Response:
    options = await service.choices(db)
    await service.mark_conflicts(db, data, user_id)
    context: dict[str, object] = {
        "recipe_id": recipe_id,
        "note": hints.note,
        "typos": _by_field(hints.typos),
        "values": data,
        "errors": errors,
        "saved": "saved" in request.query_params,
        "photo_failed": "photo_failed" in request.query_params,
        "units": list(await db.scalars(select(Unit).order_by(Unit.id))),
        "cuisines": options.names("cuisine"),
        "dish_types": options.names("dish_type"),
        "difficulties": service.DIFFICULTIES,
        # Addresses of the small pictures by the key of the photo.
        "thumbs": {
            key: photos.url(request.app.state.storage, key, "s")
            for key in [*data.photos, *(step.photo_key for step in data.steps if step.photo_key)]
        },
        "max_photos": service.MAX_PHOTOS,
        "kinds": variants.KINDS,
    }
    return await render(request, "recipes/edit.html", context, status_code)


async def _draft(db: AsyncSession, recipe_id: int, user: User) -> tuple[Recipe, RecipeRevision]:
    recipe = await service.owned(db, recipe_id, user.id)
    draft = await service.open_draft(db, recipe_id) if recipe else None
    if recipe is None or draft is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return recipe, draft


@router.get("")
async def my_recipes(request: Request, db: Db, author: Author) -> Response:
    context = {
        "rows": await service.list_own(db, author.id),
        "unread": await notifications.unread(db, author.id),
        "moderator": author.role in (MODERATOR, ADMIN),
        "visibilities": visibility.CHOICES,
    }
    return await render(request, "recipes/mine.html", context)


@router.post("/{recipe_id}/visibility", dependencies=[Depends(verify_csrf)])
async def set_visibility(request: Request, db: Db, author: Author, recipe_id: int) -> Response:
    """Who sees the recipe: chosen before it is published and changed at any time."""
    chosen = str((await request.form()).get("visibility", ""))
    recipe = await db.get(Recipe, recipe_id)
    if recipe is None or recipe.author_id != author.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    if chosen not in visibility.CHOICES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Выберите, кому показывать.")
    recipe.visibility = chosen
    await db.commit()
    return RedirectResponse("/my/recipes", status.HTTP_303_SEE_OTHER)


@router.get("/conflicts")
async def conflicts(db: Db, author: Author, name: str = "") -> substitutions.Conflicts:
    """Kinds of variant the chosen product breaks and safe alternatives, for the editor."""
    return await substitutions.conflict_kinds(db, name[:100], author.id)


@router.post("/new", dependencies=[Depends(verify_csrf)])
async def new(request: Request, db: Db, author: Author) -> Response:
    attempts = await site_settings.get_number(db, CREATIONS.attempts)
    await enforce(request.app.state.redis, CREATIONS, attempts, str(author.id))
    recipe_id = await service.create(db, author.id)
    return RedirectResponse(f"/my/recipes/{recipe_id}/edit", status.HTTP_303_SEE_OTHER)


@router.get("/{recipe_id}/edit")
async def edit_page(request: Request, db: Db, author: Author, recipe_id: int) -> Response:
    _, draft = await _draft(db, recipe_id, author)
    data = service.with_blank_rows(await service.as_data(db, draft))
    return await _editor(request, db, recipe_id, Hints.of(draft), data, {}, author.id)


@router.post("/{recipe_id}/edit", dependencies=[Depends(verify_csrf)])
async def edit(request: Request, db: Db, author: Author, recipe_id: int) -> Response:
    recipe, draft = await _draft(db, recipe_id, author)
    storage: Storage = request.app.state.storage
    form = await request.form()
    data = _read(form)
    author_id = author.id
    submitting = _field(form, "action") == "submit"
    hints = Hints.of(draft)
    before = await photos.keys_of(db, draft.id)
    storage_down = False
    try:
        problems = await _too_many(request, db, author_id, form) or await _uploads(
            form, storage, data
        )
    except StorageError:
        problems, storage_down = {}, True
    stored = set(data.fresh)
    try:
        if storage_down and submitting:
            problems = {"photos": "Хранилище фото сейчас недоступно, попробуйте позже."}
        if problems:
            raise service.RecipeError(problems)
        if submitting:
            await service.submit(db, author_id, draft, data)
            outcome = await moderation.send(db, recipe, draft)
            where = f"/my/recipes/{recipe_id}/edit" if outcome == "returned" else "/my/recipes"
            result = RedirectResponse(f"{where}?sent={outcome}", status.HTTP_303_SEE_OTHER)
        else:
            await service.save(db, author_id, draft, data)
            flag = "photo_failed=1" if storage_down else "saved=1"
            result = RedirectResponse(
                f"/my/recipes/{recipe_id}/edit?{flag}", status.HTTP_303_SEE_OTHER
            )
    except service.RecipeError as error:
        await db.rollback()
        await _forget(db, storage, before | stored)
        code = 503 if storage_down else 422
        return await _editor(
            request, db, recipe_id, hints, data, {**problems, **error.errors}, author_id, code
        )
    # Files of photos that no revision shows any more, and of uploads that were not kept.
    await _forget(db, storage, before | stored)
    return result


async def _forget(db: AsyncSession, storage: Storage, keys: set[str]) -> None:
    for key in await photos.unused(db, keys):
        await photos.remove(storage, key)


@router.post("/{recipe_id}/revise", dependencies=[Depends(verify_csrf)])
async def revise(db: Db, author: Author, recipe_id: int) -> Response:
    recipe = await service.owned(db, recipe_id, author.id)
    if recipe is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    await service.revise(db, recipe)
    return RedirectResponse(f"/my/recipes/{recipe_id}/edit", status.HTTP_303_SEE_OTHER)


async def _public_recipe(
    request: Request, db: AsyncSession, slug: str, servings: str, viewer: User | None
) -> tuple[page.Page, User | None]:
    """The page and its author, for whoever may see it; 404 when there is none for this viewer."""
    if not PATTERN.fullmatch(slug):
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    wanted = int(servings) if re.fullmatch(r"[0-9]{1,4}", servings) else None
    # The public page is the same for everyone, so it is shared; what is personal is added later.
    front = await page.stamp(db, slug)
    if front is None or not await visibility.can_see(
        db,
        front.visibility,
        front.author.id if front.author else None,
        viewer.id if viewer else None,
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    key = f"recipe:{front.key}:{wanted or ''}"
    found = await cache.cached(
        request.app.state.cache,
        _PAGE,
        key,
        lambda: page.load(db, slug, request.app.state.storage, wanted),
    )
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return found, front.author


async def _verdict(db: AsyncSession, user: User, found: page.Page) -> warnings.Verdict | None:
    if exclusions := await profiles.exclusions(db, user.id):
        return await warnings.check(
            db, exclusions, found.recipe_id, found.revision_id, found.dish_type_id
        )
    return None


# What suits a user is personal: such a page must not be kept by a shared cache.
_PERSONAL = {"Cache-Control": "private, no-store"}


@public.get("/recipe/{slug}/")
async def recipe_page(
    request: Request,
    db: Db,
    viewer: Annotated[User | None, Depends(viewing_user)],
    slug: str,
    servings: str = "",
) -> Response:
    found, author = await _public_recipe(request, db, slug, servings, viewer)
    context: dict[str, object] = {
        "recipe": found,
        "verdict": None,
        "slug": slug,
        "author": people.face(author, request.app.state.avatars) if author else None,
    }
    if viewer is None:
        return await render(request, "recipes/page.html", context)
    context["confirmed"] = viewer.email_confirmed_at is not None
    context["kept"] = await favorites.is_kept(db, viewer.id, slug)
    context["cooked"] = await cooked.state(db, viewer.id, found.recipe_id)
    context["shopping"] = await shopping.servings_of(db, shopping.Whose(viewer.id), found.recipe_id)
    context["can_report"] = (
        viewer.email_confirmed_at is not None
        and await moderation_reports.author_of(db, found.recipe_id) != viewer.id
        and not await moderation_reports.has_reported(db, found.recipe_id, viewer.id)
    )
    if context["can_report"]:
        context["report_reasons"] = moderation_reports.reasons_for(moderation_reports.RECIPE)
    verdict = await _verdict(db, viewer, found)
    context["verdict"] = verdict
    context["match"] = await match.of_recipe(
        db, request.app.state.cache, viewer.id, found.recipe_id, verdict
    )
    # Without the numbers of some product the share of the day would be wrong.
    context["fit"] = (
        None if found.missing else await match.fit(db, viewer.id, asdict(found.per_serving))
    )
    return await render(request, "recipes/page.html", context, headers=_PERSONAL)


@public.get("/cook/{slug}")
async def cook_page(
    request: Request,
    db: Db,
    viewer: Annotated[User | None, Depends(viewing_user)],
    slug: str,
    servings: str = "",
) -> Response:
    found, _ = await _public_recipe(request, db, slug, servings, viewer)
    context: dict[str, object] = {"recipe": found, "verdict": None, "slug": slug}
    if viewer is None:
        return await render(request, "recipes/cook.html", context)
    context["confirmed"] = viewer.email_confirmed_at is not None
    context["cooked"] = await cooked.state(db, viewer.id, found.recipe_id)
    context["verdict"] = await _verdict(db, viewer, found)
    return await render(request, "recipes/cook.html", context, headers=_PERSONAL)


async def _dictionaries(
    request: Request, db: AsyncSession, error: str = "", status_code: int = 200
) -> Response:
    context: dict[str, object] = {
        "error": error,
        "titles": dictionaries.TITLES,
        "lists": {kind: await dictionaries.rows(db, kind) for kind in dictionaries.KINDS},
    }
    return await render(request, "admin/dictionaries.html", context, status_code)


def _kind(kind: str) -> str:
    if kind not in dictionaries.KINDS:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return kind


@admin_router.get("")
async def dictionaries_page(request: Request, db: Db) -> Response:
    return await _dictionaries(request, db)


@admin_router.post("/{kind}", dependencies=[Depends(verify_csrf)])
async def add_row(
    request: Request, db: Db, admin: Annotated[User, Depends(require_admin)], kind: str
) -> Response:
    form = await request.form()
    admin_id = admin.id
    try:
        await dictionaries.add(db, admin_id, _kind(kind), _field(form, "name"))
    except dictionaries.NameError_ as error:
        await db.rollback()
        return await _dictionaries(request, db, error.message, 422)
    return RedirectResponse("/admin/dictionaries", status.HTTP_303_SEE_OTHER)


@admin_router.post("/{kind}/{row_id}", dependencies=[Depends(verify_csrf)])
async def rename_row(
    request: Request,
    db: Db,
    admin: Annotated[User, Depends(require_admin)],
    kind: str,
    row_id: int,
) -> Response:
    form = await request.form()
    admin_id = admin.id
    try:
        found = await dictionaries.rename(db, admin_id, _kind(kind), row_id, _field(form, "name"))
    except dictionaries.NameError_ as error:
        await db.rollback()
        return await _dictionaries(request, db, error.message, 422)
    if not found:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return RedirectResponse("/admin/dictionaries", status.HTTP_303_SEE_OTHER)
