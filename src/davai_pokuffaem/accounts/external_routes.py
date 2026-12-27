"""Starting and finishing sign-in through other services, and the page of linked ones."""

import json
import secrets
from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse, RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts import external, identities
from davai_pokuffaem.accounts.dependencies import require_user
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.accounts.routes import LOGIN_PER_ADDRESS, _address, _limit
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.core.sessions import create_session, delete_session, load_session
from davai_pokuffaem.web.pages import render

STATE_SECONDS = 600
router = APIRouter()
Db = Annotated[AsyncSession, Depends(get_db)]
SignedIn = Annotated[User, Depends(require_user)]
NO_REFERRER = {"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"}


def _providers(request: Request) -> dict[str, external.Provider]:
    found: dict[str, external.Provider] = request.app.state.providers
    return found


def _key(state: str) -> str:
    return f"external:{state}"


async def _error(request: Request, message: str, code: int) -> Response:
    return await render(request, "auth/external_error.html", {"message": message}, code)


@router.post("/auth/external/start", dependencies=[Depends(verify_csrf)])
async def start(request: Request, db: Db) -> Response:
    form = await request.form()
    name = str(form.get("provider", ""))
    provider = _providers(request).get(name)
    if provider is None and name in external.SERVICES:
        message = f"Вход через {external.SERVICES[name]} временно не работает."
        return JSONResponse({"error": message, "provider": name}, 503)
    if provider is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    await _limit(request, db, LOGIN_PER_ADDRESS, _address(request))
    session = await load_session(request)
    # A signed-in person links the service to their account; others sign in or sign up.
    user_id = session.user_id if session else None
    pending = external.Pending(
        provider.name,
        external.LINK if user_id else external.LOGIN,
        user_id,
        form.get("consent") == "on",
        external.new_verifier(),
        session.id if session else "",
    )
    state = secrets.token_urlsafe(32)
    await request.app.state.redis.set(_key(state), json.dumps(asdict(pending)), ex=STATE_SECONDS)
    response = provider.start(state, pending.verifier)
    response.headers.update(NO_REFERRER)
    return response


async def _enter(request: Request, user_id: int) -> Response:
    """Start a new session, so that an identifier known before sign-in is worthless."""
    redis = request.app.state.redis
    old = await load_session(request)
    if old is not None:
        await delete_session(redis, old)
    response: Response = RedirectResponse("/", status.HTTP_303_SEE_OTHER)
    await create_session(redis, response, user_id)
    return response


@router.get("/auth/external/{provider}/callback")
async def callback(request: Request, db: Db, provider: str, state: str = "") -> Response:
    handler = _providers(request).get(provider)
    if handler is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    # The state is used up at once: a link works one time.
    raw = await request.app.state.redis.getdel(_key(state)) if state else None
    if raw is None:
        return await _error(request, "Ссылка устарела. Начните вход заново.", 400)
    pending = external.Pending(**json.loads(raw))
    if pending.provider != provider:
        return await _error(request, "Ссылка не подходит. Начните вход заново.", 400)
    session = await load_session(request)
    if session is None or not pending.session_id or session.id != pending.session_id:
        # A link made by someone else, or sent to another browser, must not sign anyone in.
        return await _error(request, "Вход нужно завершить в том же браузере, где он начат.", 400)
    try:
        identity = await handler.finish(request, pending)
    except external.ProviderError:
        return await _error(request, f"{handler.title} не подтвердил вход.", 400)

    if pending.mode == external.LINK:
        if session.user_id != pending.user_id or pending.user_id is None:
            return await _error(request, "Войдите в тот же аккаунт и повторите.", 403)
        try:
            await identities.link(db, pending.user_id, identity)
        except identities.AlreadyLinkedError:
            message = f"Этот вход через {handler.title} уже привязан к другому аккаунту."
            return await _error(request, message, 409)
        return RedirectResponse("/account?linked=1", status.HTTP_303_SEE_OTHER)

    try:
        user_id = await identities.sign_in_or_register(db, identity, pending.consent)
    except identities.ConsentRequiredError:
        message = "Для нового аккаунта нужно согласие с политикой обработки данных."
        return await _error(request, message, 400)
    return await _enter(request, user_id)


@router.get("/account")
async def account(request: Request, db: Db, user: SignedIn, linked: str = "") -> Response:
    mine = await identities.linked(db, user.id)
    providers = _providers(request)
    context: dict[str, object] = {
        "account_email": user.email,
        "linked": [(name, providers[name].title if name in providers else name) for name in mine],
        "free": [
            (p.name, p.title) for name in providers if (p := providers[name]).name not in mine
        ],
        "can_unlink": len(mine) > 1,
        "done": bool(linked),
    }
    return await render(
        request, "account.html", context, headers={"Cache-Control": "private, no-store"}
    )


@router.post("/account/unlink/{provider}", dependencies=[Depends(verify_csrf)])
async def unlink(db: Db, user: SignedIn, provider: str) -> Response:
    try:
        await identities.unlink(db, user.id, provider)
    except identities.LastWayInError as error:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Это единственный способ входа, его нельзя убрать."
        ) from error
    return RedirectResponse("/account", status.HTTP_303_SEE_OTHER)
