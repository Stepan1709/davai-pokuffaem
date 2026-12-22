"""What happens to a sent recipe: the filters, then it is public. Knows nothing about HTTP.

Nothing waits for a person before publication: readers' reports hide what is wrong.
"""

from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.core import notifications
from davai_pokuffaem.moderation import filters
from davai_pokuffaem.recipes import service as recipes
from davai_pokuffaem.recipes import words
from davai_pokuffaem.recipes.models import RETURNED, Recipe, RecipeRevision


class Outcome(StrEnum):
    RETURNED = "returned"
    PUBLISHED = "published"


def _link(revision: RecipeRevision) -> str:
    return f"/my/recipes/{revision.recipe_id}/edit"


def _title(revision: RecipeRevision) -> str:
    return f"«{revision.title[:80]}»" if revision.title else "без названия"


async def send(db: AsyncSession, recipe: Recipe, revision: RecipeRevision) -> Outcome:
    """Check a complete recipe with the filters and publish it, or give it back."""
    revision.submitted_at = datetime.now(UTC)
    revision.note = None
    problems = filters.check(words.texts(revision))
    if problems:
        reason = "; ".join(f"{p.where}: {p.reason}" for p in problems)
        revision.status = RETURNED
        revision.note = reason
        notifications.add(
            db, recipe.author_id, f"Рецепт {_title(revision)} возвращён: {reason}", _link(revision)
        )
        await db.commit()
        return Outcome.RETURNED
    notifications.add(db, recipe.author_id, f"Рецепт {_title(revision)} опубликован.", None)
    await recipes.publish(db, recipe, revision)
    return Outcome.PUBLISHED
