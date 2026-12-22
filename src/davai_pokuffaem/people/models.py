"""Who follows whom. A follow of a closed profile waits as a request until it is accepted."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.core.db import Base

ACTIVE = "active"
PENDING = "pending"


class Follow(Base):
    __tablename__ = "follow"
    __table_args__ = (
        CheckConstraint("follower_id <> followee_id", name="not_self"),
        CheckConstraint("status IN ('active', 'pending')", name="status"),
        Index("ix_follow_followee_id_status", "followee_id", "status"),
        Index("ix_follow_followee_id_created_at", "followee_id", "created_at"),
    )

    follower_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    followee_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
