"""Administration: site settings, roles and the change log."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts import roles
from davai_pokuffaem.accounts.dependencies import require_admin
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core import site_settings
from davai_pokuffaem.core.audit import AuditLog
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.web.templating import render

AUDIT_PAGE_SIZE = 100

router = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])

Db = Annotated[AsyncSession, Depends(get_db)]
Admin = Annotated[User, Depends(require_admin)]


@router.get("", response_class=HTMLResponse)
async def index(request: Request) -> Response:
    return await render(request, "admin/index.html")


async def _settings_page(
    request: Request, values: dict[str, object], errors: dict[str, str], status_code: int = 200
) -> Response:
    context: dict[str, object] = {
        "settings": site_settings.SETTINGS,
        "values": values,
        "errors": errors,
        "saved": "saved" in request.query_params,
    }
    return await render(request, "admin/settings.html", context, status_code)


@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request, db: Db) -> Response:
    return await _settings_page(request, dict(await site_settings.get_all(db)), {})


@router.post("/settings", dependencies=[Depends(verify_csrf)])
async def save_settings(request: Request, db: Db, admin: Admin) -> Response:
    form = await request.form()
    entered: dict[str, object] = {}
    parsed: dict[str, site_settings.Value] = {}
    errors: dict[str, str] = {}
    for setting in site_settings.SETTINGS:
        text = str(form.get(setting.key, ""))
        entered[setting.key] = text
        try:
            parsed[setting.key] = setting.parse(text)
        except ValueError as error:
            errors[setting.key] = str(error)
    if errors:
        return await _settings_page(request, entered, errors, 422)
    await site_settings.save(db, admin.id, parsed)
    return RedirectResponse("/admin/settings?saved=1", status.HTTP_303_SEE_OTHER)


async def _users_page(
    request: Request, db: AsyncSession, error: str | None = None, status_code: int = 200
) -> Response:
    staff = await db.execute(
        select(User.email, User.role).where(User.role != roles.USER).order_by(User.email)
    )
    context: dict[str, object] = {
        "roles": roles.ROLES,
        "staff": staff.all(),
        "error": error,
        "saved": "saved" in request.query_params,
    }
    return await render(request, "admin/users.html", context, status_code)


@router.get("/users", response_class=HTMLResponse)
async def users_page(request: Request, db: Db) -> Response:
    return await _users_page(request, db)


@router.post("/users", dependencies=[Depends(verify_csrf)])
async def assign_role(request: Request, db: Db, admin: Admin) -> Response:
    form = await request.form()
    try:
        await roles.assign(db, admin.id, str(form.get("email", "")), str(form.get("role", "")))
    except roles.RoleError as error:
        return await _users_page(request, db, str(error), 422)
    return RedirectResponse("/admin/users?saved=1", status.HTTP_303_SEE_OTHER)


@router.get("/audit", response_class=HTMLResponse)
async def audit_page(request: Request, db: Db) -> Response:
    entries = await db.execute(
        select(
            AuditLog.created_at,
            User.email.label("actor"),
            AuditLog.action,
            AuditLog.target,
            AuditLog.details,
        )
        .outerjoin(User, User.id == AuditLog.actor_id)
        .order_by(AuditLog.id.desc())
        .limit(AUDIT_PAGE_SIZE)
    )
    return await render(request, "admin/audit.html", {"entries": entries.all()})
