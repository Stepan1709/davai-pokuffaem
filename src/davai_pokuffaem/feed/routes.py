"""The feed page, its next pages, and what was shown on screen."""

import re
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import current_user
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.challenges import service as challenges
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.core.sessions import Session
from davai_pokuffaem.feed import service
from davai_pokuffaem.moderation import reports
from davai_pokuffaem.popularity import views
from davai_pokuffaem.posts.models import Post
from davai_pokuffaem.web.pages import render

router = APIRouter()

Db = Annotated[AsyncSession, Depends(get_db)]
Viewer = Annotated[User | None, Depends(current_user)]
PRIVATE = {"Cache-Control": "private, no-store"}
_ITEM = re.compile(r"^(post|recipe):(\d{1,12})$")
MAX_SEEN = 50


@router.get("/feed")
async def feed(
    request: Request, db: Db, viewer: Viewer, tab: str = "all", sort: str = "new", cursor: str = ""
) -> Response:
    found = await service.page(
        db,
        request.app.state.storage,
        request.app.state.avatars,
        request.app.state.cache,
        viewer,
        tab,
        sort,
        cursor,
    )
    context: dict[str, object] = {
        "feed": found,
        "signed_in": viewer is not None,
        "challenges": await challenges.current(db, viewer.id if viewer else None),
        "post_reasons": reports.reasons_for(reports.POST),
    }
    return await render(request, "feed.html", context, headers=PRIVATE)


@router.post("/feed/seen")
async def seen(
    request: Request, db: Db, session: Annotated[Session, Depends(verify_csrf)]
) -> Response:
    """Items the reader had on screen: `items` is "post:12,recipe:5". A post counts a view."""
    form = await request.form()
    items = []
    for part in str(form.get("items", "")).split(",")[:MAX_SEEN]:
        if found := _ITEM.fullmatch(part.strip()):
            items.append((found[1], int(found[2])))
    if session.user_id is not None:
        await service.mark_seen(db, session.user_id, items)
    viewer = f"u{session.user_id}" if session.user_id else f"s{session.id}"
    for kind, id_ in items:
        if kind != "post":
            continue
        author = await db.scalar(select(Post.author_id).where(Post.id == id_))
        if author is not None and author != session.user_id:
            await views.record(request.app.state.redis, "post", id_, viewer)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
