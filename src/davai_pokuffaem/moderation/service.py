"""What happens to a sent recipe: filters, the model, then people. Knows nothing about HTTP."""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from davai_pokuffaem.ai import ledger
from davai_pokuffaem.ai.interface import Model, RecipeText, Unavailable
from davai_pokuffaem.core import audit, notifications, queue, site_settings
from davai_pokuffaem.moderation import filters
from davai_pokuffaem.recipes import photos, words
from davai_pokuffaem.recipes import service as recipes
from davai_pokuffaem.recipes.models import (
    RETURNED,
    SUBMITTED,
    Recipe,
    RecipeRevision,
)

KIND = "moderate_recipe"
MAX_REASON = 500

logger = logging.getLogger(__name__)


class Outcome(StrEnum):
    RETURNED = "returned"
    # Waits for a person.
    QUEUED = "queued"
    # Waits for the model; the worker takes it.
    CHECKING = "checking"


class DecisionError(Exception):
    """The recipe is not waiting for a person, or the reason is not acceptable."""

    def __init__(self, message: str, *, conflict: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.conflict = conflict


def _link(revision: RecipeRevision) -> str:
    return f"/my/recipes/{revision.recipe_id}/edit"


def _title(revision: RecipeRevision) -> str:
    return f"«{revision.title[:80]}»" if revision.title else "без названия"


async def send(db: AsyncSession, recipe: Recipe, revision: RecipeRevision, ai: Model) -> Outcome:
    """Take a complete recipe through the filters and decide who looks at it next."""
    revision.submitted_at = datetime.now(UTC)
    revision.note = None
    revision.ai_verdict = None
    revision.to_human = False
    problems = filters.check(words.texts(revision))
    if problems:
        reason = "; ".join(f"{p.where}: {p.reason}" for p in problems)
        _give_back(db, revision, recipe.author_id, reason)
        await db.commit()
        return Outcome.RETURNED
    revision.status = SUBMITTED
    mode = await site_settings.get_choice(db, site_settings.MODERATION_MODE)
    # Photos are looked at by people only: a photo that the public text does not have yet.
    shown = await photos.keys_of(db, recipe.published_revision_id)
    new_photos = await photos.keys_of(db, revision.id) - shown
    if mode == "manual" or not ai.enabled or new_photos:
        revision.to_human = True
        outcome = Outcome.QUEUED
    else:
        await queue.enqueue(db, KIND, {"revision_id": revision.id}, f"moderate:{revision.id}")
        outcome = Outcome.CHECKING
    await db.commit()
    return outcome


def _give_back(
    db: AsyncSession, revision: RecipeRevision, author_id: int | None, reason: str
) -> None:
    revision.status = RETURNED
    revision.note = reason
    revision.to_human = False
    notifications.add(
        db, author_id, f"Рецепт {_title(revision)} возвращён: {reason}", _link(revision)
    )


async def judge(sessions: async_sessionmaker[AsyncSession], ai: Model, revision_id: int) -> None:
    """The job: ask the model, publish what is clean, pass the rest to people."""
    async with sessions() as db:
        revision = await recipes.load_revision(db, revision_id)
        if revision is None or not _waits_for_model(revision):
            return
        fields = words.texts(revision)
    try:
        if not ai.enabled:
            raise Unavailable
        answer = await ledger.call(
            sessions, "moderate", ai.name, lambda: ai.moderate(RecipeText(fields))
        )
    except queue.Postpone:
        raise
    except Exception as error:
        # Switched off, no answer, an answer that breaks the schema: a person decides.
        logger.warning(
            "model gave no verdict for revision %s: %s", revision_id, type(error).__name__
        )
        answer = None
    async with sessions() as db:
        revision = await db.scalar(
            select(RecipeRevision).where(RecipeRevision.id == revision_id).with_for_update()
        )
        if revision is None or not _waits_for_model(revision):
            return
        recipe = await db.get(Recipe, revision.recipe_id)
        assert recipe is not None  # noqa: S101 - a revision always has its recipe
        if answer is None:
            revision.ai_verdict = "unavailable"
            revision.to_human = True
        else:
            revision.ai_verdict = answer.verdict
            revision.typos = words.trusted(fields, [t.model_dump() for t in answer.typos])
            if revision.typos:
                notifications.add(
                    db,
                    recipe.author_id,
                    f"В рецепте {_title(revision)} возможны опечатки, они отмечены в редакторе.",
                    "/my/recipes",
                )
            if answer.verdict == "clean":
                notifications.add(
                    db, recipe.author_id, f"Рецепт {_title(revision)} опубликован.", None
                )
                await recipes.publish(db, recipe, revision)
                return
            revision.to_human = True
        await db.commit()


def _waits_for_model(revision: RecipeRevision) -> bool:
    return revision.status == SUBMITTED and not revision.to_human and revision.ai_verdict is None


@dataclass
class Waiting:
    revision_id: int
    title: str
    ai_verdict: str | None
    submitted_at: datetime | None
    changes_published: bool


async def waiting(db: AsyncSession) -> list[Waiting]:
    rows = await db.execute(
        select(RecipeRevision, Recipe.published_revision_id)
        .join(Recipe, Recipe.id == RecipeRevision.recipe_id)
        .where(RecipeRevision.status == SUBMITTED, RecipeRevision.to_human.is_(True))
        .order_by(RecipeRevision.submitted_at, RecipeRevision.id)
        .limit(200)
    )
    return [
        Waiting(rev.id, rev.title, rev.ai_verdict, rev.submitted_at, published is not None)
        for rev, published in rows
    ]


async def _claim(db: AsyncSession, revision_id: int) -> tuple[Recipe, RecipeRevision]:
    revision = await db.scalar(
        select(RecipeRevision).where(RecipeRevision.id == revision_id).with_for_update()
    )
    if revision is None:
        raise DecisionError("Рецепта нет в очереди.")
    if revision.status != SUBMITTED or not revision.to_human:
        raise DecisionError("По этому рецепту решение уже принято.", conflict=True)
    recipe = await db.get(Recipe, revision.recipe_id)
    assert recipe is not None  # noqa: S101 - a revision always has its recipe
    return recipe, revision


async def approve(db: AsyncSession, moderator_id: int, revision_id: int) -> str:
    recipe, revision = await _claim(db, revision_id)
    audit.record(
        db,
        moderator_id,
        "moderation.published",
        f"recipe:{recipe.id}",
        {"revision": revision.id, "ai": revision.ai_verdict},
    )
    notifications.add(db, recipe.author_id, f"Рецепт {_title(revision)} опубликован.", None)
    try:
        return await recipes.publish(db, recipe, revision)
    except recipes.RecipeError as error:
        raise DecisionError(" ".join(error.errors.values()), conflict=True) from error


async def send_back(db: AsyncSession, moderator_id: int, revision_id: int, reason: str) -> None:
    reason = " ".join(reason.split())
    if not reason or len(reason) > MAX_REASON or not reason.isprintable():
        raise DecisionError(f"Укажите причину, до {MAX_REASON} символов.")
    recipe, revision = await _claim(db, revision_id)
    audit.record(
        db,
        moderator_id,
        "moderation.returned",
        f"recipe:{recipe.id}",
        {"revision": revision.id, "reason": reason},
    )
    _give_back(db, revision, recipe.author_id, reason)
    await db.commit()
