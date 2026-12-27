"""What the frontend needs on every page: who is signed in, the token for forms, the services."""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts import external
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core import notifications
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.core.sessions import create_session, load_session, renew_session
from davai_pokuffaem.ingredients import service as products
from davai_pokuffaem.people import service as people
from davai_pokuffaem.streaks import service as streaks
from davai_pokuffaem.year import service as year

router = APIRouter(prefix="/api")
Db = Annotated[AsyncSession, Depends(get_db)]


@router.get("/token")
async def token(request: Request) -> Response:
    """Only the token for forms: a like need not learn everything about the person."""
    current = await load_session(request)
    cookie = Response()
    if current is None:
        current = await create_session(request.app.state.redis, cookie)
    response = JSONResponse(
        {"csrf_token": current.csrf_token}, headers={"Cache-Control": "private, no-store"}
    )
    response.raw_headers.extend(h for h in cookie.raw_headers if h[0] == b"set-cookie")
    return response


@router.get("/session")
async def session(request: Request, db: Db) -> Response:
    """The session of this browser. A new visitor gets one, so that forms have a token."""
    current = await load_session(request)
    cookie = Response()
    if current is None:
        current = await create_session(request.app.state.redis, cookie)
    user = await db.get(User, current.user_id) if current.user_id is not None else None
    if user is not None:
        await renew_session(request.app.state.redis, cookie, current)
        await streaks.visited(request.app.state.redis, db, user.id)
    body = {
        "csrf_token": current.csrf_token,
        "user": None
        if user is None
        else {
            "id": user.id,
            "email": user.email,
            "role": user.role,
            "confirmed": user.email_confirmed_at is not None,
            "unread": await notifications.unread(db, user.id),
            "face": asdict(people.face(user, request.app.state.avatars)),
            "year": asdict(year.offer(user)),
        },
        "providers": [asdict(offer) for offer in external.offered(request.app.state.providers)],
    }
    response = JSONResponse(body, headers={"Cache-Control": "private, no-store"})
    response.raw_headers.extend(h for h in cookie.raw_headers if h[0] == b"set-cookie")
    return response


@router.get("/ingredients/suggest")
async def suggest_products(db: Db, q: str = "") -> list[str]:
    """Hints for the product fields of the catalog: open to guests, checked products only."""
    return await products.suggest(db, q[:100])
