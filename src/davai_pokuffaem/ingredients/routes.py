"""Pages of the product directory: proposals by authors and administration."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import FormData, UploadFile

from davai_pokuffaem.accounts.dependencies import require_admin, require_confirmed
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core import site_settings
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.core.limits import Rule, enforce
from davai_pokuffaem.ingredients import import_csv, service
from davai_pokuffaem.ingredients.models import Ingredient, IngredientTag, Tag, Unit
from davai_pokuffaem.web.pages import render

PROPOSALS = Rule("proposal-user", site_settings.PROPOSALS_PER_USER, window_seconds=60 * 60)
LIST_SIZE = 100

router = APIRouter(prefix="/ingredients")
admin_router = APIRouter(prefix="/admin/ingredients", dependencies=[Depends(require_admin)])

Db = Annotated[AsyncSession, Depends(get_db)]
Author = Annotated[User, Depends(require_confirmed)]
Admin = Annotated[User, Depends(require_admin)]


def _text(form: FormData, key: str) -> str:
    return str(form.get(key, ""))


def _nutrients(form: FormData) -> dict[str, str]:
    return {key: _text(form, key) for key, _, _ in service.NUTRIENTS}


async def _propose_page(
    request: Request, values: dict[str, str], errors: dict[str, str], status_code: int = 200
) -> Response:
    context: dict[str, object] = {
        "nutrients": service.NUTRIENTS,
        "values": values,
        "errors": errors,
        "sent": "sent" in request.query_params,
    }
    return await render(request, "ingredients/propose.html", context, status_code)


@router.get("/search", dependencies=[Depends(require_confirmed)])
async def search(db: Db, author: Author, q: str = "") -> list[str]:
    """Names for the hints in recipe forms."""
    found = await service.search(db, q, author.id, limit=10)
    return [item.name for item in found]


@router.get("/propose", dependencies=[Depends(require_confirmed)])
async def propose_page(request: Request) -> Response:
    return await _propose_page(request, {}, {})


@router.post("/propose", dependencies=[Depends(verify_csrf)])
async def propose(request: Request, db: Db, author: Author) -> Response:
    attempts = await site_settings.get_number(db, PROPOSALS.attempts)
    await enforce(request.app.state.redis, PROPOSALS, attempts, str(author.id))
    form = await request.form()
    data = service.ProductData(
        name=_text(form, "name"), source=service.AUTHOR_SOURCE, nutrients=_nutrients(form)
    )
    try:
        await service.create(db, author.id, data, proposed_by=author.id)
    except service.ProductError as error:
        values = {"name": data.name, **_nutrients(form)}
        return await _propose_page(request, values, error.errors, 422)
    return RedirectResponse("/ingredients/propose?sent=1", status.HTTP_303_SEE_OTHER)


@admin_router.get("")
async def product_list(request: Request, db: Db, q: str = "", pending: bool = False) -> Response:
    statement = select(Ingredient).order_by(Ingredient.name_normalized).limit(LIST_SIZE)
    if pending:
        statement = statement.where(Ingredient.status == service.PENDING)
    if query := service.normalize(q):
        # The administrator searches everything, including unchecked products.
        query = query if query.isprintable() else ""
        statement = statement.where(Ingredient.name_normalized.contains(query, autoescape=True))
    products = list(await db.scalars(statement))
    tagged = await db.execute(
        select(IngredientTag.ingredient_id, Tag.name)
        .join(Tag, Tag.id == IngredientTag.tag_id)
        .where(IngredientTag.ingredient_id.in_([product.id for product in products]))
        .order_by(Tag.name)
    )
    tags: dict[int, list[str]] = {}
    for ingredient_id, name in tagged:
        tags.setdefault(ingredient_id, []).append(name)
    context: dict[str, object] = {
        "products": products,
        "tags": tags,
        "q": q,
        "pending": pending,
        "limit": LIST_SIZE,
    }
    return await render(request, "admin/ingredients.html", context)


@admin_router.post("/verify", dependencies=[Depends(verify_csrf)])
async def verify(request: Request, db: Db, admin: Admin) -> Response:
    form = await request.form()
    ids = [str(value) for value in form.getlist("ids")]
    await service.verify(db, admin.id, [int(i) for i in ids if i.isdecimal() and len(i) < 10])
    return RedirectResponse("/admin/ingredients?pending=1", status.HTTP_303_SEE_OTHER)


async def _import_page(
    request: Request,
    report: import_csv.Report | None = None,
    error: str = "",
    status_code: int = 200,
) -> Response:
    context: dict[str, object] = {
        "report": report,
        "summary": import_csv.summary(report) if report else "",
        "error": error,
        "columns": import_csv.COLUMNS,
    }
    return await render(request, "admin/import.html", context, status_code)


@admin_router.get("/import")
async def import_page(request: Request) -> Response:
    return await _import_page(request)


@admin_router.get("/import/template.csv")
async def import_template() -> Response:
    return Response(
        import_csv.TEMPLATE,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="products.csv"'},
    )


@admin_router.post("/import", dependencies=[Depends(verify_csrf)])
async def import_file(request: Request, db: Db, admin: Admin) -> Response:
    form = await request.form()
    upload = form.get("file")
    if not isinstance(upload, UploadFile):
        return await _import_page(request, error="Выберите файл.", status_code=422)
    content = await upload.read(import_csv.MAX_BYTES + 1)
    verified = _text(form, "verified") == "on"
    try:
        report = await import_csv.run(db, admin.id, content, verified=verified)
    except import_csv.FileError as error:
        return await _import_page(request, error=str(error), status_code=422)
    return await _import_page(request, report)


async def _product_page(
    request: Request,
    db: AsyncSession,
    ingredient_id: int | None,
    values: dict[str, object],
    errors: dict[str, str],
    status_code: int = 200,
) -> Response:
    context: dict[str, object] = {
        "ingredient_id": ingredient_id,
        "values": values,
        "errors": errors,
        "saved": "saved" in request.query_params,
        "nutrients": service.NUTRIENTS,
        "sources": service.SOURCES,
        "tags": list(await db.scalars(select(Tag).order_by(Tag.kind, Tag.name))),
        "units": list(await db.scalars(select(Unit).order_by(Unit.id))),
    }
    return await render(request, "admin/ingredient.html", context, status_code)


async def _read_form(request: Request, db: AsyncSession) -> service.ProductData:
    form = await request.form()
    tag_ids = set(await db.scalars(select(Tag.id)))
    unit_ids = list(await db.scalars(select(Unit.id)))
    return service.ProductData(
        name=_text(form, "name"),
        source=_text(form, "source"),
        nutrients=_nutrients(form),
        density=_text(form, "density"),
        parent=_text(form, "parent"),
        synonyms=_text(form, "synonyms"),
        alternatives=_text(form, "alternatives"),
        tag_ids=[i for i in tag_ids if str(i) in form.getlist("tags")],
        unit_grams={i: _text(form, f"unit_{i}") for i in unit_ids},
        verified=_text(form, "verified") == "on",
    )


def _as_values(data: service.ProductData) -> dict[str, object]:
    """What was entered, to show it again next to the errors."""
    return {
        "name": data.name,
        "source": data.source,
        **data.nutrients,
        "density": data.density,
        "parent": data.parent,
        "synonyms": data.synonyms.splitlines(),
        "alternatives": data.alternatives.splitlines(),
        "tag_ids": list(data.tag_ids),
        "unit_grams": {str(key): value for key, value in data.unit_grams.items()},
        "verified": data.verified,
    }


async def _existing(db: AsyncSession, ingredient_id: int) -> Ingredient:
    ingredient = await service.load(db, ingredient_id)
    if ingredient is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return ingredient


@admin_router.get("/new")
async def new_page(request: Request, db: Db) -> Response:
    values: dict[str, object] = {
        "synonyms": [],
        "alternatives": [],
        "tag_ids": [],
        "unit_grams": {},
        "verified": True,
    }
    return await _product_page(request, db, None, values, {})


@admin_router.post("/new", dependencies=[Depends(verify_csrf)])
async def create(request: Request, db: Db, admin: Admin) -> Response:
    data = await _read_form(request, db)
    try:
        ingredient_id = await service.create(db, admin.id, data)
    except service.ProductError as error:
        await db.rollback()
        return await _product_page(request, db, None, _as_values(data), error.errors, 422)
    return RedirectResponse(
        f"/admin/ingredients/{ingredient_id}?saved=1", status.HTTP_303_SEE_OTHER
    )


@admin_router.get("/{ingredient_id}")
async def edit_page(request: Request, db: Db, ingredient_id: int) -> Response:
    ingredient = await _existing(db, ingredient_id)
    values = service.summary(
        ingredient,
        await service.parent_name(db, ingredient),
        await service.alternatives_of(db, ingredient.id),
    )
    return await _product_page(request, db, ingredient_id, values, {})


@admin_router.post("/{ingredient_id}", dependencies=[Depends(verify_csrf)])
async def save(request: Request, db: Db, admin: Admin, ingredient_id: int) -> Response:
    ingredient = await _existing(db, ingredient_id)
    data = await _read_form(request, db)
    admin_id = admin.id
    try:
        await service.update(db, admin_id, ingredient, data)
    except service.ProductError as error:
        await db.rollback()
        return await _product_page(request, db, ingredient_id, _as_values(data), error.errors, 422)
    return RedirectResponse(
        f"/admin/ingredients/{ingredient_id}?saved=1", status.HTTP_303_SEE_OTHER
    )


@admin_router.post("/{ingredient_id}/delete", dependencies=[Depends(verify_csrf)])
async def delete(db: Db, admin: Admin, ingredient_id: int) -> Response:
    try:
        rejected = await service.reject(db, admin.id, ingredient_id)
    except service.ProductInUseError:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Продукт указан в рецептах: сначала подтвердите или замените его.",
        ) from None
    if not rejected:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return RedirectResponse("/admin/ingredients?pending=1", status.HTTP_303_SEE_OTHER)
