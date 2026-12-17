"""Who changed what in the administration."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.core.db import Base


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Empty for changes made from the command line.
    actor_id: Mapped[int | None] = mapped_column(
        ForeignKey("user.id", ondelete="SET NULL"), index=True
    )
    action: Mapped[str] = mapped_column(String(64))
    # Ids and keys only, so that deleting an account leaves no personal data here.
    target: Mapped[str] = mapped_column(String(200))
    details: Mapped[dict[str, object]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


def record(
    db: AsyncSession, actor_id: int | None, action: str, target: str, details: dict[str, object]
) -> None:
    """Add an entry to the caller's transaction."""
    db.add(AuditLog(actor_id=actor_id, action=action, target=target, details=details))
