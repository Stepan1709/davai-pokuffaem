"""The questionnaire of a user and what does not suit them. Exists only with a consent."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.accounts import models as accounts_models  # noqa: F401
from davai_pokuffaem.core.db import Base
from davai_pokuffaem.ingredients import models as ingredient_models  # noqa: F401


class Diet(Base):
    """A way of eating; what it forbids is data: `diet_ban`."""

    __tablename__ = "diet"

    code: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(32))


class DietBan(Base):
    __tablename__ = "diet_ban"

    diet_code: Mapped[str] = mapped_column(
        ForeignKey("diet.code", ondelete="CASCADE"), primary_key=True
    )
    tag_id: Mapped[int] = mapped_column(ForeignKey("tag.id", ondelete="CASCADE"), primary_key=True)


class HealthProfile(Base):
    __tablename__ = "health_profile"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    goal: Mapped[str | None] = mapped_column(String(16))
    diet: Mapped[str | None] = mapped_column(ForeignKey("diet.code", ondelete="SET NULL"))
    # Daily targets, as the user wants them.
    kcal: Mapped[int | None]
    protein: Mapped[int | None]
    fat: Mapped[int | None]
    carbs: Mapped[int | None]
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class DietaryExclusion(Base):
    """A tag (an allergen) or a product that does not suit the user."""

    __tablename__ = "dietary_exclusion"
    __table_args__ = (
        CheckConstraint("(tag_id IS NULL) <> (ingredient_id IS NULL)", name="one_target"),
        UniqueConstraint("user_id", "tag_id"),
        UniqueConstraint("user_id", "ingredient_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    tag_id: Mapped[int | None] = mapped_column(ForeignKey("tag.id", ondelete="CASCADE"))
    ingredient_id: Mapped[int | None] = mapped_column(
        ForeignKey("ingredient.id", ondelete="CASCADE")
    )
    # allergy or dislike
    reason: Mapped[str] = mapped_column(String(8))
