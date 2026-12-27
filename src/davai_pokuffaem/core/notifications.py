"""Notices for a user on the site: what the site says, and what other people did.

A notice of the site has the kind "system". A notice about a person (a like, a comment, a
new follower) names that person as its actor; one does not get notices of one's own acts,
and the same act is not told twice while the first notice is still unread.
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse, RedirectResponse, Response
from sqlalchemy import DateTime, ForeignKey, Index, String, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.accounts.dependencies import require_confirmed
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import Base, get_db
from davai_pokuffaem.core.storage import Storage
from davai_pokuffaem.people import service as people
from davai_pokuffaem.web.pages import render
from davai_pokuffaem.web.plain import plain

MAX_SHOWN = 50
# What the bell shows at once.
LATEST = 8

SYSTEM = "system"
RECIPE_LIKE = "recipe_like"
POST_LIKE = "post_like"
COMMENT_LIKE = "comment_like"
COMMENT = "comment"
REPLY = "reply"
RECIPE_IN_POST = "recipe_in_post"
FOLLOWER = "follower"
FOLLOW_REQUEST = "follow_request"
FOLLOW_ACCEPTED = "follow_accepted"
STREAK_INVITE = "streak_invite"
STREAK_ACCEPTED = "streak_accepted"
STREAK_CHEER = "streak_cheer"
BOARD_INVITE = "board_invite"
BOARD_JOINED = "board_joined"
SNAP = "snap"
SNAP_LIKE = "snap_like"

Db = Annotated[AsyncSession, Depends(get_db)]
router = APIRouter()


class Notification(Base):
    __tablename__ = "notification"
    __table_args__ = (Index("ix_notification_user_id_id", "user_id", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(String(500))
    link: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    kind: Mapped[str] = mapped_column(String(32), server_default=SYSTEM)
    # Who did what the notice is about; the notice goes with their account.
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"))
    recipe_id: Mapped[int | None] = mapped_column(ForeignKey("recipe.id", ondelete="CASCADE"))
    post_id: Mapped[int | None] = mapped_column(ForeignKey("post.id", ondelete="CASCADE"))
    comment_id: Mapped[int | None] = mapped_column(ForeignKey("comment.id", ondelete="CASCADE"))
    snap_id: Mapped[int | None] = mapped_column(ForeignKey("snap.id", ondelete="CASCADE"))


def add(db: AsyncSession, user_id: int | None, text: str, link: str | None = None) -> None:
    """Add a notice to the caller's transaction; a recipe whose author left has no one to tell."""
    if user_id is not None:
        db.add(Notification(user_id=user_id, text=text[:500], link=link))


async def tell(
    db: AsyncSession,
    user_id: int | None,
    actor_id: int,
    kind: str,
    text: str,
    link: str | None = None,
    **targets: int | None,
) -> None:
    """A notice about what another person did, in the caller's transaction.

    Nothing for one's own acts, and nothing new while the same notice is still unread.
    """
    if user_id is None or user_id == actor_id:
        return
    same = select(Notification.id).where(
        Notification.user_id == user_id,
        Notification.actor_id == actor_id,
        Notification.kind == kind,
        Notification.read_at.is_(None),
    )
    if kind in (BOARD_INVITE, BOARD_JOINED):
        # One person may ask to several boards; the link tells them apart.
        same = same.where(Notification.link == link)
    for column, value in targets.items():
        same = same.where(getattr(Notification, column) == value)
    if await db.scalar(same.limit(1)) is not None:
        return
    db.add(
        Notification(
            user_id=user_id, actor_id=actor_id, kind=kind, text=text[:500], link=link, **targets
        )
    )


async def withdraw(db: AsyncSession, actor_id: int, kind: str, **targets: int) -> None:
    """Take back an unread notice of an act undone, such as a like; a read one stays."""
    gone = delete(Notification).where(
        Notification.actor_id == actor_id,
        Notification.kind == kind,
        Notification.read_at.is_(None),
    )
    for column, value in targets.items():
        gone = gone.where(getattr(Notification, column) == value)
    await db.execute(gone)


async def unread(db: AsyncSession, user_id: int) -> int:
    return (
        await db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user_id, Notification.read_at.is_(None))
        )
        or 0
    )


def _shown(row: Notification, actor: User | None, avatars: Storage) -> dict[str, object]:
    return {
        "id": row.id,
        "kind": row.kind,
        "text": row.text,
        "link": row.link,
        "created_at": row.created_at,
        "read": row.read_at is not None,
        "actor": people.face(actor, avatars) if actor else None,
    }


async def latest(
    db: AsyncSession, user_id: int, avatars: Storage, limit: int
) -> list[dict[str, object]]:
    rows = await db.execute(
        select(Notification, User)
        .outerjoin(User, User.id == Notification.actor_id)
        .where(Notification.user_id == user_id)
        .order_by(Notification.id.desc())
        .limit(limit)
    )
    return [_shown(row, actor, avatars) for row, actor in rows]


async def mark_read(db: AsyncSession, user_id: int, notice_id: int | None = None) -> None:
    query = update(Notification).where(
        Notification.user_id == user_id, Notification.read_at.is_(None)
    )
    if notice_id is not None:
        query = query.where(Notification.id == notice_id)
    await db.execute(query.values(read_at=func.now()))
    await db.commit()


@router.get("/api/notifications")
async def bell(
    request: Request, db: Db, user: Annotated[User, Depends(require_confirmed)]
) -> Response:
    """What the bell shows: the newest notices and how many are unread."""
    user_id = user.id
    body = {
        "unread": await unread(db, user_id),
        "rows": await latest(db, user_id, request.app.state.avatars, LATEST),
    }
    return JSONResponse(plain(body), headers={"Cache-Control": "private, no-store"})


@router.post("/api/notifications/read", dependencies=[Depends(verify_csrf)])
async def read_all(db: Db, user: Annotated[User, Depends(require_confirmed)]) -> Response:
    await mark_read(db, user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/my/notifications/{notice_id}/open")
async def open_notice(
    db: Db, user: Annotated[User, Depends(require_confirmed)], notice_id: int
) -> Response:
    """Follow a notice: it becomes read, and the browser goes where it points."""
    link = await db.scalar(
        select(Notification.link).where(
            Notification.id == notice_id, Notification.user_id == user.id
        )
    )
    await mark_read(db, user.id, notice_id)
    target = (
        link if link and link.startswith("/") and not link.startswith("//") else "/my/notifications"
    )
    return RedirectResponse(target, status.HTTP_303_SEE_OTHER)


@router.get("/my/notifications")
async def notifications(
    request: Request, db: Db, user: Annotated[User, Depends(require_confirmed)]
) -> Response:
    user_id = user.id
    rows = await latest(db, user_id, request.app.state.avatars, MAX_SHOWN)
    response = await render(request, "notifications.html", {"rows": rows})
    # They are marked as read once they have been shown.
    await mark_read(db, user_id)
    return response
