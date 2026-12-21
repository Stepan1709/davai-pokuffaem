"""Registration, sign-in and sign-out pages."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts import service
from davai_pokuffaem.accounts.dependencies import require_user
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core import site_settings
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.core.limits import Rule, clear, enforce
from davai_pokuffaem.core.sessions import (
    COOKIE_NAME,
    Session,
    create_session,
    delete_session,
    delete_user_sessions,
    load_session,
)
from davai_pokuffaem.web.templating import render

REGISTER_PER_ADDRESS = Rule(
    "register-ip", site_settings.REGISTER_PER_ADDRESS, window_seconds=60 * 60
)
LOGIN_PER_ADDRESS = Rule("login-ip", site_settings.LOGIN_PER_ADDRESS, window_seconds=15 * 60)
LOGIN_PER_EMAIL = Rule("login-email", site_settings.LOGIN_PER_EMAIL, window_seconds=15 * 60)
FORGOT_PER_ADDRESS = Rule("forgot-ip", site_settings.FORGOT_PER_ADDRESS, window_seconds=60 * 60)
FORGOT_PER_EMAIL = Rule("forgot-email", site_settings.FORGOT_PER_EMAIL, window_seconds=60 * 60)
RESEND_PER_USER = Rule("resend-user", site_settings.RESEND_PER_USER, window_seconds=60 * 60)
# A token in the address must not travel on to other pages.
NO_REFERRER = {"Referrer-Policy": "no-referrer"}
BAD_LINK = "Ссылка недействительна или устарела."

router = APIRouter(prefix="/auth")

Db = Annotated[AsyncSession, Depends(get_db)]
CsrfSession = Annotated[Session, Depends(verify_csrf)]
SignedIn = Annotated[User, Depends(require_user)]


def _address(request: Request) -> str:
    # Behind a proxy uvicorn fills this from headers of trusted proxies only.
    return request.client.host if request.client else "unknown"


async def _limit(request: Request, db: AsyncSession, rule: Rule, subject: str) -> None:
    attempts = await site_settings.get_number(db, rule.attempts)
    await enforce(request.app.state.redis, rule, attempts, subject)


async def _form_page(
    request: Request, name: str, context: dict[str, object], status_code: int = 200
) -> Response:
    """Render a form, giving a new visitor a session to hold the CSRF token."""
    context = {
        **context,
        "providers": [(p.name, p.title) for p in request.app.state.providers.values()],
    }
    session = await load_session(request)
    cookie = Response()
    if session is None:
        session = await create_session(request.app.state.redis, cookie)
    response = await render(request, name, {**context, "session": session}, status_code)
    response.raw_headers.extend(h for h in cookie.raw_headers if h[0] == b"set-cookie")
    return response


async def _sign_in(request: Request, old: Session, user_id: int, target: str = "/") -> Response:
    """Start a new session so that an id known before sign-in is worthless."""
    redis = request.app.state.redis
    response = RedirectResponse(target, status.HTTP_303_SEE_OTHER)
    await delete_session(redis, old)
    await create_session(redis, response, user_id)
    return response


@router.get("/register", response_class=HTMLResponse)
async def register_page(request: Request) -> Response:
    return await _form_page(request, "auth/register.html", {"errors": {}, "email": ""})


@router.post("/register")
async def register(
    request: Request,
    session: CsrfSession,
    db: Db,
    email: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
    consent: Annotated[str, Form()] = "",
) -> Response:
    await _limit(request, db, REGISTER_PER_ADDRESS, _address(request))
    try:
        user = await service.register(db, email, password, consent=consent == "on")
    except service.RegistrationError as error:
        context: dict[str, object] = {"errors": error.errors, "email": email}
        return await _form_page(request, "auth/register.html", context, 422)
    return await _sign_in(request, session, user.id, "/auth/pending")


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, reset: bool = False) -> Response:
    context: dict[str, object] = {"error": None, "email": "", "reset": reset}
    return await _form_page(request, "auth/login.html", context)


@router.post("/login")
async def login(
    request: Request,
    session: CsrfSession,
    db: Db,
    email: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
) -> Response:
    await _limit(request, db, LOGIN_PER_ADDRESS, _address(request))
    await _limit(request, db, LOGIN_PER_EMAIL, service.normalize_email(email))
    user_id = await service.authenticate(db, email, password)
    if user_id is None:
        context: dict[str, object] = {"error": "Неверная почта или пароль.", "email": email}
        return await _form_page(request, "auth/login.html", context, 422)
    return await _sign_in(request, session, user_id)


@router.post("/logout")
async def logout(request: Request, session: CsrfSession) -> Response:
    await delete_session(request.app.state.redis, session)
    response: Response = RedirectResponse("/", status.HTTP_303_SEE_OTHER)
    if request.headers.get("hx-request"):
        response = Response(headers={"HX-Redirect": "/"})
    response.delete_cookie(COOKIE_NAME, httponly=True, secure=True, samesite="lax")
    return response


@router.get("/pending", response_class=HTMLResponse)
async def pending_page(request: Request, user: SignedIn, sent: bool = False) -> Response:
    context: dict[str, object] = {"confirmed": user.email_confirmed_at is not None, "sent": sent}
    return await _form_page(request, "auth/pending.html", context)


@router.post("/resend", dependencies=[Depends(verify_csrf)])
async def resend(request: Request, user: SignedIn, db: Db) -> Response:
    await _limit(request, db, RESEND_PER_USER, str(user.id))
    await service.request_confirmation(db, user.id)
    return RedirectResponse("/auth/pending?sent=1", status.HTTP_303_SEE_OTHER)


async def _token_page(
    request: Request, name: str, context: dict[str, object], status_code: int = 200
) -> Response:
    response = await _form_page(request, name, context, status_code)
    response.headers.update(NO_REFERRER)
    return response


@router.get("/confirm", response_class=HTMLResponse)
async def confirm_page(request: Request, token: str = "", done: bool = False) -> Response:
    # Confirming takes a button press: mail scanners open links on their own.
    context: dict[str, object] = {"token": token, "done": done, "error": None}
    return await _token_page(request, "auth/confirm.html", context)


@router.post("/confirm", dependencies=[Depends(verify_csrf)])
async def confirm(request: Request, db: Db, token: Annotated[str, Form()] = "") -> Response:
    try:
        await service.confirm_email(db, token)
    except service.LinkError:
        context: dict[str, object] = {"token": token, "done": False, "error": BAD_LINK}
        return await _token_page(request, "auth/confirm.html", context, 422)
    return RedirectResponse("/auth/confirm?done=1", status.HTTP_303_SEE_OTHER)


@router.get("/forgot", response_class=HTMLResponse)
async def forgot_page(request: Request, sent: bool = False) -> Response:
    return await _form_page(request, "auth/forgot.html", {"sent": sent})


@router.post("/forgot", dependencies=[Depends(verify_csrf)])
async def forgot(request: Request, db: Db, email: Annotated[str, Form()] = "") -> Response:
    await _limit(request, db, FORGOT_PER_ADDRESS, _address(request))
    await _limit(request, db, FORGOT_PER_EMAIL, service.normalize_email(email))
    await service.request_password_reset(db, email)
    return RedirectResponse("/auth/forgot?sent=1", status.HTTP_303_SEE_OTHER)


@router.get("/reset", response_class=HTMLResponse)
async def reset_page(request: Request, token: str = "") -> Response:
    return await _token_page(request, "auth/reset.html", {"token": token, "error": None})


@router.post("/reset", dependencies=[Depends(verify_csrf)])
async def reset(
    request: Request,
    db: Db,
    token: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
) -> Response:
    try:
        user = await service.reset_password(db, token, password)
    except (service.LinkError, service.WeakPasswordError) as error:
        context: dict[str, object] = {"token": token, "error": str(error) or BAD_LINK}
        return await _token_page(request, "auth/reset.html", context, 422)
    redis = request.app.state.redis
    await delete_user_sessions(redis, user.id)
    await clear(redis, LOGIN_PER_EMAIL, user.email or "")
    return RedirectResponse("/auth/login?reset=1", status.HTTP_303_SEE_OTHER)
