"""Notices for a user on the site: a recipe returned, published, a misprint found."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import DateTime, ForeignKey, String, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.accounts.dependencies import require_confirmed
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core.db import Base, get_db
from davai_pokuffaem.web.templating import render

MAX_SHOWN = 50

Db = Annotated[AsyncSession, Depends(get_db)]
router = APIRouter()


class Notification(Base):
    __tablename__ = "notification"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(String(500))
    link: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


def add(db: AsyncSession, user_id: int | None, text: str, link: str | None = None) -> None:
    """Add a notice to the caller's transaction; a recipe whose author left has no one to tell."""
    if user_id is not None:
        db.add(Notification(user_id=user_id, text=text[:500], link=link))


async def unread(db: AsyncSession, user_id: int) -> int:
    return (
        await db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user_id, Notification.read_at.is_(None))
        )
        or 0
    )


@router.get("/my/notifications", response_class=HTMLResponse)
async def notifications(
    request: Request, db: Db, user: Annotated[User, Depends(require_confirmed)]
) -> Response:
    user_id = user.id
    rows = list(
        await db.scalars(
            select(Notification)
            .where(Notification.user_id == user_id)
            .order_by(Notification.id.desc())
            .limit(MAX_SHOWN)
        )
    )
    response = await render(request, "notifications.html", {"rows": rows})
    # They are marked as read once they have been shown.
    await db.execute(
        update(Notification)
        .where(Notification.user_id == user_id, Notification.read_at.is_(None))
        .values(read_at=func.now())
    )
    await db.commit()
    return response
