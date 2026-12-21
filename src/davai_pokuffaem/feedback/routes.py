"""The feedback form for everyone and the administrator's list and file."""

import csv
import io
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import require_admin, viewing_user
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core import site_settings
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.core.limits import Rule, enforce
from davai_pokuffaem.core.sessions import create_session, load_session
from davai_pokuffaem.feedback.models import Feedback
from davai_pokuffaem.web.templating import render

MAX_TEXT = 2000
FIRST_ASK_AFTER = timedelta(days=1)
MAX_LISTED = 200
SENDING = Rule("feedback-ip", site_settings.FEEDBACK_PER_ADDRESS, window_seconds=60 * 60)

router = APIRouter()
admin_router = APIRouter(prefix="/admin/feedback", dependencies=[Depends(require_admin)])
Db = Annotated[AsyncSession, Depends(get_db)]


def _clean(value: str, limit: int) -> str | None:
    """The text without stray spaces; None when it is too long or has control characters."""
    value = value.replace("\r\n", "\n").strip()
    if len(value) > limit or any(not c.isprintable() and c not in "\n\t" for c in value):
        return None
    return value


async def _form(
    request: Request, values: dict[str, str], error: str = "", status_code: int = 200
) -> Response:
    """The form; a new visitor gets a session to hold the CSRF token."""
    session = await load_session(request)
    cookie = Response()
    if session is None:
        session = await create_session(request.app.state.redis, cookie)
    context = {"session": session, "values": values, "error": error, "thanks": False}
    response = await render(request, "feedback.html", context, status_code)
    response.raw_headers.extend(h for h in cookie.raw_headers if h[0] == b"set-cookie")
    return response


@router.get("/feedback", response_class=HTMLResponse)
async def form(request: Request, sent: str = "") -> Response:
    if sent:
        return await render(request, "feedback.html", {"thanks": True, "values": {}, "error": ""})
    return await _form(request, {"text": ""})


@router.get("/feedback/prompt", response_class=HTMLResponse)
async def prompt(
    request: Request, db: Db, viewer: Annotated[User | None, Depends(viewing_user)]
) -> Response:
    """The window that asks a user for feedback, or nothing. Asking is written down at once."""
    nothing = Response(status_code=status.HTTP_204_NO_CONTENT)
    if viewer is None:
        return nothing
    days = await site_settings.get_number(db, site_settings.FEEDBACK_ASK_DAYS)
    now = datetime.now(UTC)
    again = viewer.feedback_asked_at is None or viewer.feedback_asked_at < now - timedelta(
        days=days
    )
    new = viewer.created_at > now - FIRST_ASK_AFTER
    answered = await db.scalar(select(Feedback.id).where(Feedback.user_id == viewer.id).limit(1))
    if days == 0 or not again or new or answered is not None:
        return nothing
    viewer.feedback_asked_at = now
    await db.commit()
    session = await load_session(request)
    token = session.csrf_token if session else ""
    return await render(
        request,
        "feedback_prompt.html",
        {"csrf_token": token},
        headers={"Cache-Control": "private, no-store"},
    )


@router.post("/feedback", dependencies=[Depends(verify_csrf)])
async def send(
    request: Request, db: Db, viewer: Annotated[User | None, Depends(viewing_user)]
) -> Response:
    form = await request.form()
    raw_text = str(form.get("text", ""))
    text = _clean(raw_text, MAX_TEXT)
    inline = "inline" in form
    if not text:
        message = f"Напишите сообщение не длиннее {MAX_TEXT} символов."
        if inline:
            return Response(message, status.HTTP_422_UNPROCESSABLE_CONTENT)
        values = {"text": raw_text[: MAX_TEXT + 1]}
        return await _form(request, values, message, status.HTTP_422_UNPROCESSABLE_CONTENT)
    attempts = await site_settings.get_number(db, SENDING.attempts)
    address = request.client.host if request.client else "unknown"
    await enforce(request.app.state.redis, SENDING, attempts, address)
    db.add(Feedback(user_id=viewer.id if viewer else None, text=text))
    await db.commit()
    if inline:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return RedirectResponse("/feedback?sent=1", status.HTTP_303_SEE_OTHER)


async def _messages(db: AsyncSession, limit: int | None) -> list[tuple[Feedback, str | None]]:
    query = (
        select(Feedback, User.email)
        .join(User, User.id == Feedback.user_id, isouter=True)
        .order_by(Feedback.id.desc())
    )
    rows = await db.execute(query.limit(limit) if limit else query)
    return [(message, email) for message, email in rows]


@admin_router.get("", response_class=HTMLResponse)
async def listing(request: Request, db: Db) -> Response:
    context: dict[str, object] = {"messages": await _messages(db, MAX_LISTED)}
    return await render(request, "admin/feedback.html", context)


def _cell(value: str) -> str:
    """Spreadsheets run text that starts like a formula; a quote in front stops that."""
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


@admin_router.get("/export.csv")
async def export(db: Db) -> Response:
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    writer.writerow(["id", "created_at", "account", "text"])
    for message, email in await _messages(db, None):
        writer.writerow(
            [
                message.id,
                message.created_at.isoformat(timespec="seconds"),
                _cell(email or ""),
                _cell(message.text),
            ]
        )
    return Response(
        "\ufeff" + out.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="feedback.csv"'},
    )
