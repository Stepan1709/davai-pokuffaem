"""Sets of recipes: of a day (by slots), for an occasion, for a birthday."""

from datetime import date, datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import false

from davai_pokuffaem.core.db import Base
from davai_pokuffaem.recipes import models as recipe_models  # noqa: F401


class Collection(Base):
    __tablename__ = "collection"
    __table_args__ = (
        # One set of the day per date, one birthday set.
        Index(
            "ix_collection_daily_day", "day", unique=True, postgresql_where=text("kind = 'daily'")
        ),
        Index(
            "ix_collection_birthday", "kind", unique=True,
            postgresql_where=text("kind = 'birthday'"),
        ),
    )  # fmt: skip

    id: Mapped[int] = mapped_column(primary_key=True)
    # daily, special or birthday
    kind: Mapped[str] = mapped_column(String(8))
    day: Mapped[date | None]
    title: Mapped[str] = mapped_column(String(100), server_default="")
    # Set by an editor: the assembly leaves it as it is.
    manual: Mapped[bool] = mapped_column(server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CollectionItem(Base):
    __tablename__ = "collection_item"
    __table_args__ = (UniqueConstraint("collection_id", "slot", "position"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    collection_id: Mapped[int] = mapped_column(ForeignKey("collection.id", ondelete="CASCADE"))
    # breakfast, lunch, dinner, snack; empty outside the set of a day
    slot: Mapped[str] = mapped_column(String(16), server_default="")
    position: Mapped[int]
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipe.id", ondelete="CASCADE"), index=True)
