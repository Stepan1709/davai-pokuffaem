"""CSRF protection: a token kept in the session plus an Origin check."""

import secrets
from urllib.parse import urlsplit

from fastapi import HTTPException, Request, status

from davai_pokuffaem.core.sessions import Session, load_session

FIELD_NAME = "csrf_token"
HEADER_NAME = "x-csrf-token"


async def verify_csrf(request: Request) -> Session:
    """Dependency for every request that changes something."""
    rejected = HTTPException(
        status.HTTP_403_FORBIDDEN,
        "Страница устарела. Обновите её и отправьте форму ещё раз.",
    )
    origin = request.headers.get("origin")
    if origin is not None and urlsplit(origin).netloc != request.headers.get("host"):
        raise rejected
    session = await load_session(request)
    if session is None:
        raise rejected
    token = request.headers.get(HEADER_NAME)
    if token is None:
        value = (await request.form()).get(FIELD_NAME)
        token = value if isinstance(value, str) else ""
    if not secrets.compare_digest(token.encode(), session.csrf_token.encode()):
        raise rejected
    return session
