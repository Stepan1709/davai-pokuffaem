"""Pages of recipes: the public one and the author's editor."""

import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import FormData

from davai_pokuffaem.accounts.dependencies import require_confirmed
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core import site_settings
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.core.limits import Rule, enforce
from davai_pokuffaem.ingredients.models import Unit
from davai_pokuffaem.recipes import page, service
from davai_pokuffaem.recipes.models import Recipe, RecipeRevision
from davai_pokuffaem.recipes.slug import PATTERN
from davai_pokuffaem.web.templating import render, templates

CREATIONS = Rule("recipe-user", site_settings.RECIPES_PER_USER, window_seconds=60 * 60)
ROW_LIMIT = 100

templates.env.filters["num"] = page.number

router = APIRouter(prefix="/my/recipes", dependencies=[Depends(require_confirmed)])
public = APIRouter()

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
            )
        )
    steps = [
        service.StepData(_field(form, f"step_text_{i}"), _field(form, f"step_minutes_{i}"))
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
    )


async def _editor(
    request: Request,
    db: AsyncSession,
    recipe_id: int,
    data: service.RecipeData,
    errors: dict[str, str],
    status_code: int = 200,
) -> Response:
    context: dict[str, object] = {
        "recipe_id": recipe_id,
        "values": data,
        "errors": errors,
        "saved": "saved" in request.query_params,
        "units": list(await db.scalars(select(Unit).order_by(Unit.id))),
        "cuisines": service.CUISINES,
        "dish_types": service.DISH_TYPES,
        "difficulties": service.DIFFICULTIES,
    }
    return await render(request, "recipes/edit.html", context, status_code)


async def _draft(db: AsyncSession, recipe_id: int, user: User) -> tuple[Recipe, RecipeRevision]:
    recipe = await service.owned(db, recipe_id, user.id)
    draft = await service.open_draft(db, recipe_id) if recipe else None
    if recipe is None or draft is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return recipe, draft


@router.get("", response_class=HTMLResponse)
async def my_recipes(request: Request, db: Db, author: Author) -> Response:
    return await render(
        request, "recipes/mine.html", {"rows": await service.list_own(db, author.id)}
    )


@router.post("/new", dependencies=[Depends(verify_csrf)])
async def new(request: Request, db: Db, author: Author) -> Response:
    attempts = await site_settings.get_number(db, CREATIONS.attempts)
    await enforce(request.app.state.redis, CREATIONS, attempts, str(author.id))
    recipe_id = await service.create(db, author.id)
    return RedirectResponse(f"/my/recipes/{recipe_id}/edit", status.HTTP_303_SEE_OTHER)


@router.get("/{recipe_id}/edit", response_class=HTMLResponse)
async def edit_page(request: Request, db: Db, author: Author, recipe_id: int) -> Response:
    _, draft = await _draft(db, recipe_id, author)
    data = service.with_blank_rows(await service.as_data(db, draft))
    return await _editor(request, db, recipe_id, data, {})


@router.post("/{recipe_id}/edit", dependencies=[Depends(verify_csrf)])
async def edit(request: Request, db: Db, author: Author, recipe_id: int) -> Response:
    recipe, draft = await _draft(db, recipe_id, author)
    form = await request.form()
    data = _read(form)
    author_id = author.id
    try:
        if _field(form, "action") == "submit":
            slug = await service.submit(db, author_id, recipe, draft, data)
            return RedirectResponse(f"/recipe/{slug}/", status.HTTP_303_SEE_OTHER)
        await service.save(db, author_id, draft, data)
    except service.RecipeError as error:
        await db.rollback()
        return await _editor(request, db, recipe_id, data, error.errors, 422)
    return RedirectResponse(f"/my/recipes/{recipe_id}/edit?saved=1", status.HTTP_303_SEE_OTHER)


@router.post("/{recipe_id}/revise", dependencies=[Depends(verify_csrf)])
async def revise(db: Db, author: Author, recipe_id: int) -> Response:
    recipe = await service.owned(db, recipe_id, author.id)
    if recipe is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    await service.revise(db, recipe)
    return RedirectResponse(f"/my/recipes/{recipe_id}/edit", status.HTTP_303_SEE_OTHER)


@public.get("/recipe/{slug}/", response_class=HTMLResponse)
async def recipe_page(request: Request, db: Db, slug: str, servings: str = "") -> Response:
    if not PATTERN.fullmatch(slug):
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    wanted = int(servings) if re.fullmatch(r"[0-9]{1,4}", servings) else None
    found = await page.load(db, slug, wanted)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return await render(request, "recipes/page.html", {"recipe": found})
