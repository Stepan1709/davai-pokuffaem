"""A page tells it was seen: sent by the browser once the page is open, not by preloading."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.core.sessions import Session
from davai_pokuffaem.popularity import models as _models  # noqa: F401 (the table)
from davai_pokuffaem.popularity import views
from davai_pokuffaem.talk import service as talk

router = APIRouter()

Db = Annotated[AsyncSession, Depends(get_db)]


async def _record(request: Request, session: Session, target: talk.Target | None) -> Response:
    # Nothing to see, or the author looking at their own page: not a view.
    if target is not None and (session.user_id is None or session.user_id != target.owner_id):
        viewer = f"u{session.user_id}" if session.user_id else f"s{session.id}"
        await views.record(request.app.state.redis, target.kind, target.id, viewer)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/views/recipe/{slug}")
async def recipe_seen(
    request: Request, db: Db, session: Annotated[Session, Depends(verify_csrf)], slug: str
) -> Response:
    return await _record(request, session, await talk.recipe(db, slug, session.user_id))


@router.post("/views/post/{post_id}")
async def post_seen(
    request: Request, db: Db, session: Annotated[Session, Depends(verify_csrf)], post_id: int
) -> Response:
    return await _record(request, session, await talk.post(db, post_id, session.user_id))
