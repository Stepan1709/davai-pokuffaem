"""The editor asks for a draft card."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import require_editor
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.content import drafts
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.recipes import service as recipes
from davai_pokuffaem.web.templating import render

router = APIRouter(prefix="/admin/drafts", dependencies=[Depends(require_editor)])

Db = Annotated[AsyncSession, Depends(get_db)]
Editor = Annotated[User, Depends(require_editor)]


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
