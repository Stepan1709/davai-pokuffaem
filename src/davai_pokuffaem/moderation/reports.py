"""A reader complains with a reason from a list; enough complaints hide the thing until a
moderator decides."""

from dataclasses import dataclass

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import func as sql

from davai_pokuffaem.core import audit, notifications, site_settings
from davai_pokuffaem.moderation.models import Report
from davai_pokuffaem.recipes.models import Recipe, RecipeRevision

MAX_COMMENT = 200
RECIPE = "recipe"
# One list for everything; "composition" makes sense for recipes only. "Other" stays last.
REASONS = {
    "spam": "Спам или реклама",
    "abuse": "Оскорбления или травля",
    "nsfw": "Непристойное или шокирующее",
    "danger": "Опасно для здоровья",
    "composition": "Ошибки в составе или КБЖУ",
    "stolen": "Чужой рецепт или фото",
    "fraud": "Мошенничество",
    "other": "Другое",
}
ONLY_RECIPES = frozenset({"composition"})


def reasons_for(target_type: str) -> dict[str, str]:
    return {
        code: name
        for code, name in REASONS.items()
        if target_type == RECIPE or code not in ONLY_RECIPES
    }


class ReportError(Exception):
    def __init__(self, message: str, *, conflict: bool = False, forbidden: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.conflict = conflict
        self.forbidden = forbidden


async def has_reported(db: AsyncSession, recipe_id: int, user_id: int) -> bool:
    return (
        await db.scalar(
            select(Report.id).where(Report.recipe_id == recipe_id, Report.user_id == user_id)
        )
        is not None
    )


async def author_of(db: AsyncSession, recipe_id: int) -> int | None:
    return await db.scalar(select(Recipe.author_id).where(Recipe.id == recipe_id))


async def file(
    db: AsyncSession, recipe_id: int, user_id: int, reason: str, comment: str = ""
) -> bool:
    """Record one complaint. Returns True when it hid the recipe."""
    if reason not in reasons_for(RECIPE):
        raise ReportError("Выберите причину жалобы из списка.")
    comment = " ".join(comment.split())
    if len(comment) > MAX_COMMENT or not comment.isprintable():
        raise ReportError(f"Описание жалобы не длиннее {MAX_COMMENT} символов.")
    recipe = await db.scalar(select(Recipe).where(Recipe.id == recipe_id).with_for_update())
    if recipe is None or recipe.hidden or recipe.published_revision_id is None:
        raise ReportError("Рецепта нет.")
    if recipe.author_id == user_id:
        raise ReportError("Нельзя жаловаться на свой рецепт.", forbidden=True)
    if await has_reported(db, recipe_id, user_id):
        raise ReportError("Вы уже жаловались на этот рецепт.", conflict=True)
    db.add(
        Report(
            recipe_id=recipe_id,
            user_id=user_id,
            target_type=RECIPE,
            reason_code=reason,
            comment=comment or None,
        )
    )
    try:
        await db.flush()
    except IntegrityError as error:
        await db.rollback()
        raise ReportError("Вы уже жаловались на этот рецепт.", conflict=True) from error
    limit = await site_settings.get_number(db, site_settings.REPORT_THRESHOLD_RECIPE)
    count = await db.scalar(
        select(func.count())
        .select_from(Report)
        .where(Report.recipe_id == recipe_id, Report.resolved_at.is_(None))
    )
    hide = (count or 0) >= limit
    if hide:
        recipe.hidden = True
        title = await db.scalar(
            select(RecipeRevision.title).where(RecipeRevision.id == recipe.published_revision_id)
        )
        notifications.add(
            db,
            recipe.author_id,
            f"Рецепт «{(title or '')[:80]}» скрыт после жалоб и ждёт проверки модератора.",
            None,
        )
    await db.commit()
    return hide


@dataclass
class Reported:
    recipe_id: int
    title: str
    reasons: list[str]


async def hidden_queue(db: AsyncSession) -> list[Reported]:
    """Hidden recipes with complaints nobody has looked at yet, oldest first."""
    rows = await db.execute(
        select(Recipe.id, RecipeRevision.title, func.min(Report.created_at))
        .join(RecipeRevision, RecipeRevision.id == Recipe.published_revision_id)
        .join(Report, Report.recipe_id == Recipe.id)
        .where(Recipe.hidden.is_(True), Report.resolved_at.is_(None))
        .group_by(Recipe.id, RecipeRevision.title)
        .order_by(func.min(Report.created_at))
        .limit(200)
    )
    queue = []
    for recipe_id, title, _ in rows:
        reasons = [
            f"{REASONS.get(code, code)}: {comment}" if comment else REASONS.get(code, code)
            for code, comment in await db.execute(
                select(Report.reason_code, Report.comment)
                .where(Report.recipe_id == recipe_id, Report.resolved_at.is_(None))
                .order_by(Report.id)
            )
        ]
        queue.append(Reported(recipe_id, title, reasons))
    return queue


async def decide(db: AsyncSession, moderator_id: int, recipe_id: int, restore: bool) -> None:
    """Close the complaints; the recipe is shown again or stays hidden."""
    recipe = await db.scalar(select(Recipe).where(Recipe.id == recipe_id).with_for_update())
    open_reports = (
        await db.scalar(
            select(func.count())
            .select_from(Report)
            .where(Report.recipe_id == recipe_id, Report.resolved_at.is_(None))
        )
        or 0
    )
    if recipe is None or not recipe.hidden or not open_reports:
        raise ReportError("По этому рецепту решение уже принято.", conflict=True)
    await db.execute(
        update(Report)
        .where(Report.recipe_id == recipe_id, Report.resolved_at.is_(None))
        .values(resolved_at=sql.now())
    )
    recipe.hidden = not restore
    audit.record(
        db,
        moderator_id,
        "moderation.restored" if restore else "moderation.kept_hidden",
        f"recipe:{recipe_id}",
        {"reports": open_reports},
    )
    await db.commit()
