"""Recipes: a permanent record, and revisions that hold the content."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from davai_pokuffaem.core.db import Base

# Products and units are referred to by name below, so their tables must be known.
from davai_pokuffaem.ingredients import models as ingredient_models  # noqa: F401

DRAFT = "draft"
SUBMITTED = "submitted"
RETURNED = "returned"
PUBLISHED = "published"
SUPERSEDED = "superseded"
# The author can change these; a submitted text waits for a decision.
EDITABLE = (DRAFT, RETURNED)
OPEN = (DRAFT, RETURNED, SUBMITTED)


class Cuisine(Base):
    """Cuisines a recipe can belong to; the administrator can add more."""

    __tablename__ = "cuisine"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(40))
    position: Mapped[int]


class DishType(Base):
    __tablename__ = "dish_type"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(40))
    position: Mapped[int]


class Recipe(Base):
    __tablename__ = "recipe"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Given when the recipe is first published.
    slug: Mapped[str | None] = mapped_column(String(64), unique=True)
    # Empty after the author deletes the account: the recipe stays.
    author_id: Mapped[int | None] = mapped_column(
        ForeignKey("user.id", ondelete="SET NULL"), index=True
    )
    # The code of the row the recipe was loaded from; loading it again changes nothing.
    import_key: Mapped[str | None] = mapped_column(String(64), unique=True)
    hidden: Mapped[bool] = mapped_column(server_default=false())
    # Raised by database triggers when the public page changes; part of its cache key.
    page_version: Mapped[int] = mapped_column(BigInteger, server_default=text("1"))
    # Readers see only this revision.
    published_revision_id: Mapped[int | None] = mapped_column(
        ForeignKey("recipe_revision.id", ondelete="SET NULL", use_alter=True)
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Who may see it: everyone ("public"), the author's followers, or the author alone.
    visibility: Mapped[str] = mapped_column(String(16), server_default="public")
    comments_enabled: Mapped[bool] = mapped_column(server_default=true())
    # Kept by triggers on likes and comments.
    like_count: Mapped[int] = mapped_column(server_default="0")
    comment_count: Mapped[int] = mapped_column(server_default="0")
    # Moved in by the worker from Redis; one person counts once a day.
    view_count: Mapped[int] = mapped_column(server_default="0")
    # How quickly it gains attention now; the worker recounts it.
    trend_score: Mapped[float] = mapped_column(server_default="0")
    # What it is popular over: "hour", "day" or "week".
    trend_label: Mapped[str | None] = mapped_column(String(4))


class Favorite(Base):
    """A recipe a user keeps in their list; one row per user and recipe."""

    __tablename__ = "favorite"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    recipe_id: Mapped[int] = mapped_column(
        ForeignKey("recipe.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Cooked(Base):
    """«Я приготовил»: a person cooked the recipe at this time."""

    __tablename__ = "cooked"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    recipe_id: Mapped[int] = mapped_column(
        ForeignKey("recipe.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    cooked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)


class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredient"

    id: Mapped[int] = mapped_column(primary_key=True)
    revision_id: Mapped[int] = mapped_column(
        ForeignKey("recipe_revision.id", ondelete="CASCADE"), index=True
    )
    # The same in every revision of the recipe, so that changes can follow a line.
    line_key: Mapped[uuid.UUID]
    position: Mapped[int]
    group_name: Mapped[str] = mapped_column(String(50), server_default="")
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredient.id"), index=True)
    # Empty means "to taste".
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    unit_id: Mapped[int | None] = mapped_column(ForeignKey("unit.id"))
    grams: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    optional: Mapped[bool] = mapped_column(server_default=false())


class RecipeStep(Base):
    __tablename__ = "recipe_step"

    id: Mapped[int] = mapped_column(primary_key=True)
    revision_id: Mapped[int] = mapped_column(
        ForeignKey("recipe_revision.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    timer_seconds: Mapped[int | None]
    # The key of the photo of this step, see recipes.photos.
    photo_key: Mapped[str | None] = mapped_column(String(22), index=True)


class RecipePhoto(Base):
    """A photo of the dish. Revisions share keys: a file is deleted when no revision uses it."""

    __tablename__ = "recipe_photo"

    id: Mapped[int] = mapped_column(primary_key=True)
    revision_id: Mapped[int] = mapped_column(
        ForeignKey("recipe_revision.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    key: Mapped[str] = mapped_column(String(22), index=True)
    width: Mapped[int]
    height: Mapped[int]


class RecipeRevision(Base):
    __tablename__ = "recipe_revision"
    __table_args__ = (
        UniqueConstraint("recipe_id", "number"),
        # One unfinished text at a time.
        Index(
            "uq_recipe_revision_one_open",
            "recipe_id",
            unique=True,
            postgresql_where=text("status IN ('draft', 'returned', 'submitted')"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipe.id", ondelete="CASCADE"), index=True)
    number: Mapped[int]
    status: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(100), server_default="")
    description: Mapped[str] = mapped_column(Text, server_default="")
    cuisine_id: Mapped[int | None] = mapped_column(
        ForeignKey("cuisine.id", ondelete="SET NULL"), index=True
    )
    dish_type_id: Mapped[int | None] = mapped_column(
        ForeignKey("dish_type.id", ondelete="SET NULL"), index=True
    )
    difficulty: Mapped[str | None] = mapped_column(String(8))
    servings: Mapped[int] = mapped_column(server_default="4")
    active_minutes: Mapped[int | None]
    total_minutes: Mapped[int | None]
    finished_weight: Mapped[Decimal | None] = mapped_column(Numeric(9, 2))
    # Nutrition of the whole dish, counted when the revision is saved.
    kcal_total: Mapped[Decimal] = mapped_column(Numeric(10, 2), server_default="0")
    protein_total: Mapped[Decimal] = mapped_column(Numeric(10, 2), server_default="0")
    fat_total: Mapped[Decimal] = mapped_column(Numeric(10, 2), server_default="0")
    carbs_total: Mapped[Decimal] = mapped_column(Numeric(10, 2), server_default="0")
    weight_g: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    nutrition_missing: Mapped[list[str]] = mapped_column(JSON, server_default=text("'[]'"))
    # Why the filters gave it back.
    note: Mapped[str | None] = mapped_column(Text)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Possible misprints found by the model: field, word, suggestion.
    typos: Mapped[list[dict[str, str]]] = mapped_column(JSON, server_default=text("'[]'"))
    # Counted when the revision is saved, for filters: a sporty dish (by its nutrition) and the
    # nutrition of each variant that is offered, kind -> totals.
    sporty: Mapped[bool] = mapped_column(server_default=false())
    variants: Mapped[dict[str, dict[str, object]]] = mapped_column(
        JSON, server_default=text("'{}'")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    ingredients: Mapped[list[RecipeIngredient]] = relationship(
        lazy="raise", cascade="all, delete-orphan", order_by=RecipeIngredient.position
    )
    steps: Mapped[list[RecipeStep]] = relationship(
        lazy="raise", cascade="all, delete-orphan", order_by=RecipeStep.position
    )
    photos: Mapped[list[RecipePhoto]] = relationship(
        lazy="raise", cascade="all, delete-orphan", order_by=RecipePhoto.position
    )


class VariantBan(Base):
    """A tag that a kind of variant forbids; the rules of a kind are data, not code."""

    __tablename__ = "variant_ban"

    kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    tag_id: Mapped[int] = mapped_column(ForeignKey("tag.id", ondelete="CASCADE"), primary_key=True)


class Substitution(Base):
    """What to put instead of a line of a recipe for a kind of variant."""

    __tablename__ = "substitution"
    __table_args__ = (UniqueConstraint("revision_id", "line_key", "kind"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    revision_id: Mapped[int] = mapped_column(
        ForeignKey("recipe_revision.id", ondelete="CASCADE"), index=True
    )
    line_key: Mapped[uuid.UUID]
    kind: Mapped[str] = mapped_column(String(16))
    # Empty means: leave the line out.
    ingredient_id: Mapped[int | None] = mapped_column(ForeignKey("ingredient.id"))
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    unit_id: Mapped[int | None] = mapped_column(ForeignKey("unit.id"))
    grams: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    origin: Mapped[str] = mapped_column(String(8))
    # active, pending (the product is not checked yet) or awaiting_author (the line changed).
    status: Mapped[str] = mapped_column(String(16))
    # The line as it was when the substitution was confirmed: ingredient and grams.
    line_sig: Mapped[str] = mapped_column(String(48))
