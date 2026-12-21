"""The editor asks for a draft card; the administrator loads recipes and sees the coverage."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import UploadFile

from davai_pokuffaem.accounts.dependencies import require_admin, require_editor
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.content import drafts, recipe_csv, report
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.recipes import service as recipes
from davai_pokuffaem.web.templating import render

router = APIRouter(prefix="/admin/drafts", dependencies=[Depends(require_editor)])

Db = Annotated[AsyncSession, Depends(get_db)]
Editor = Annotated[User, Depends(require_editor)]
Admin = Annotated[User, Depends(require_admin)]

admin_router = APIRouter(prefix="/admin/content", dependencies=[Depends(require_admin)])


@router.get("", response_class=HTMLResponse)
async def page(request: Request) -> Response:
    context: dict[str, object] = {"enabled": request.app.state.ai.enabled}
    return await render(request, "content/drafts.html", context)


@router.post("", dependencies=[Depends(verify_csrf)])
async def ask(request: Request, db: Db, editor: Editor) -> Response:
    form = await request.form()
    title = " ".join(str(form.get("title", "")).split())
    notes = str(form.get("notes", "")).strip()
    if not request.app.state.ai.enabled:
        raise HTTPException(status.HTTP_409_CONFLICT, "ИИ не подключён.")
    if not title or len(title) > recipes.MAX_TITLE or not title.isprintable():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Нужно название блюда.")
    if len(notes) > drafts.MAX_NOTES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Заметки слишком длинные.")
    await drafts.ask(db, editor.id, title, notes.replace("\x00", ""))
    return RedirectResponse("/my/recipes", status.HTTP_303_SEE_OTHER)


async def _content_page(
    request: Request,
    db: AsyncSession,
    result: recipe_csv.Report | None = None,
    error: str = "",
    status_code: int = 200,
) -> Response:
    context: dict[str, object] = {
        "coverage": await report.build(db),
        "result": result,
        "error": error,
        "columns": recipe_csv.COLUMNS,
    }
    return await render(request, "content/coverage.html", context, status_code)


@admin_router.get("", response_class=HTMLResponse)
async def content_page(request: Request, db: Db) -> Response:
    return await _content_page(request, db)


@admin_router.get("/template.csv")
async def template() -> Response:
    return Response(
        recipe_csv.TEMPLATE,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="recipes.csv"'},
    )


@admin_router.post("/import", dependencies=[Depends(verify_csrf)])
async def import_file(request: Request, db: Db, admin: Admin) -> Response:
    form = await request.form()
    upload = form.get("file")
    if not isinstance(upload, UploadFile):
        return await _content_page(request, db, error="Выберите файл.", status_code=422)
    content = await upload.read(recipe_csv.MAX_BYTES + 1)
    try:
        result = await recipe_csv.run(db, admin.id, content, publish="publish" in form)
    except recipe_csv.FileError as error:
        return await _content_page(request, db, error=str(error), status_code=422)
    return await _content_page(request, db, result)
