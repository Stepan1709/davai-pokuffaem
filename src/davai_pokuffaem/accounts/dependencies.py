"""Who is making the request and what they may do."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.core.sessions import load_session


async def current_user(
    request: Request, db: Annotated[AsyncSession, Depends(get_db)]
) -> User | None:
    session = await load_session(request)
    if session is None or session.user_id is None:
        return None
    return await db.get(User, session.user_id)


async def require_user(user: Annotated[User | None, Depends(current_user)]) -> User:
    if user is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Войдите, чтобы продолжить.")
    return user


async def require_confirmed(user: Annotated[User, Depends(require_user)]) -> User:
    """Until the e-mail is confirmed an account has only the rights of a guest."""
    if user.email_confirmed_at is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Подтвердите почту по ссылке из письма.")
    return user
