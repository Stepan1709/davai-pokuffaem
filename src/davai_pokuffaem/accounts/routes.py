"""Registration, sign-in and sign-out pages."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts import service
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.core.limits import Limit, enforce
from davai_pokuffaem.core.sessions import (
    COOKIE_NAME,
    Session,
    create_session,
    delete_session,
    load_session,
)
from davai_pokuffaem.web.templating import render

REGISTER_PER_ADDRESS = Limit("register-ip", attempts=5, window_seconds=60 * 60)
LOGIN_PER_ADDRESS = Limit("login-ip", attempts=20, window_seconds=15 * 60)
LOGIN_PER_EMAIL = Limit("login-email", attempts=5, window_seconds=15 * 60)

router = APIRouter(prefix="/auth")

Db = Annotated[AsyncSession, Depends(get_db)]
CsrfSession = Annotated[Session, Depends(verify_csrf)]


def _address(request: Request) -> str:
    # Behind a proxy uvicorn fills this from headers of trusted proxies only.
    return request.client.host if request.client else "unknown"


async def _form_page(
    request: Request, name: str, context: dict[str, object], status_code: int = 200
) -> Response:
    """Render a form, giving a new visitor a session to hold the CSRF token."""
    session = await load_session(request)
    cookie = Response()
    if session is None:
        session = await create_session(request.app.state.redis, cookie)
    response = await render(request, name, {**context, "session": session}, status_code)
    response.raw_headers.extend(h for h in cookie.raw_headers if h[0] == b"set-cookie")
    return response


async def _sign_in(request: Request, old: Session, user_id: int) -> Response:
    """Start a new session so that an id known before sign-in is worthless."""
    redis = request.app.state.redis
    response = RedirectResponse("/", status.HTTP_303_SEE_OTHER)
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
    await enforce(request.app.state.redis, REGISTER_PER_ADDRESS, _address(request))
    try:
        user = await service.register(db, email, password, consent=consent == "on")
    except service.RegistrationError as error:
        context: dict[str, object] = {"errors": error.errors, "email": email}
        return await _form_page(request, "auth/register.html", context, 422)
    return await _sign_in(request, session, user.id)


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request) -> Response:
    return await _form_page(request, "auth/login.html", {"error": None, "email": ""})


@router.post("/login")
async def login(
    request: Request,
    session: CsrfSession,
    db: Db,
    email: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
) -> Response:
    redis = request.app.state.redis
    await enforce(redis, LOGIN_PER_ADDRESS, _address(request))
    await enforce(redis, LOGIN_PER_EMAIL, service.normalize_email(email))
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
