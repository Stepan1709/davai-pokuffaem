"""A draft card written by the model for an editor, who finishes and publishes it."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from davai_pokuffaem.ai import ledger, providers
from davai_pokuffaem.ai.interface import CardDraft
from davai_pokuffaem.core import notifications, queue
from davai_pokuffaem.ingredients import service as products
from davai_pokuffaem.ingredients.models import Unit
from davai_pokuffaem.recipes import service as recipes
from davai_pokuffaem.recipes.models import Recipe
from davai_pokuffaem.settings import Settings

KIND = "draft"
MAX_NOTES = 2000


async def ask(db: AsyncSession, editor_id: int, title: str, notes: str) -> None:
    """Start an empty draft under the editor's name and leave the writing to the worker."""
    recipe_id = await recipes.create(db, editor_id)
    revision = await recipes.open_draft(db, recipe_id)
    assert revision is not None  # noqa: S101 - just created
    revision.title = title
    await queue.enqueue(db, KIND, {"recipe_id": recipe_id, "notes": notes}, f"{KIND}:{recipe_id}")
    await db.commit()


async def _fill(db: AsyncSession, recipe_id: int, card: CardDraft) -> None:
    revision = await recipes.open_draft(db, recipe_id)
    author_id = await db.scalar(select(Recipe.author_id).where(Recipe.id == recipe_id))
    # The editor may have started writing already: their text is not touched.
    if revision is None or author_id is None or revision.ingredients or revision.steps:
        return
    data = await recipes.as_data(db, revision)
    gram = await db.scalar(select(Unit.id).where(Unit.code == "g"))
    unknown = []
    data.lines = []
    for line in card.lines:
        if await products.find(db, line.name, author_id) is None:
            unknown.append(line.name)
            continue
        quantity = str(line.grams) if line.grams is not None else ""
        data.lines.append(recipes.LineData(name=line.name, quantity=quantity, unit_id=gram))
    data.description = card.description
    data.servings = str(card.servings)
    data.steps = [recipes.StepData(text=step) for step in card.steps]
    title = revision.title
    note = f"Черновик «{title}» готов: проверьте его перед отправкой."
    if unknown:
        note += " Нет в справочнике: " + ", ".join(unknown) + "."
    notifications.add(db, author_id, note, f"/my/recipes/{recipe_id}/edit")
    await recipes.save(db, author_id, revision, data)


def handlers(
    settings: Settings, sessions: async_sessionmaker[AsyncSession]
) -> dict[str, queue.Handler]:
    ai = providers.build(settings.ai_provider)

    async def draft(payload: dict[str, object]) -> None:
        recipe_id, notes = payload["recipe_id"], payload["notes"]
        assert isinstance(recipe_id, int) and isinstance(notes, str)  # noqa: S101 - ours
        if not ai.enabled:
            return
        async with sessions() as db:
            revision = await recipes.open_draft(db, recipe_id)
            if revision is None:
                return
            title = revision.title
        card = await ledger.call(sessions, KIND, ai.name, lambda: ai.draft_card(title, notes))
        async with sessions() as db:
            await _fill(db, recipe_id, card)

    return {KIND: draft}
