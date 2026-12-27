"""A reader complains with a reason from a list; enough complaints hide the thing until a
moderator decides. Recipes, posts and profiles are reported the same way."""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import func as sql

from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core import audit, notifications, site_settings
from davai_pokuffaem.moderation.models import Report
from davai_pokuffaem.people import avatars as pictures
from davai_pokuffaem.posts.models import Post
from davai_pokuffaem.recipes.models import Recipe, RecipeRevision
from davai_pokuffaem.snaps.models import Snap
from davai_pokuffaem.talk.models import Comment

MAX_COMMENT = 200
RECIPE = "recipe"
POST = "post"
PROFILE = "profile"
COMMENT = "comment"
SNAP = "snap"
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


@dataclass(frozen=True)
class Kind:
    """How one kind of thing is reported: its table, its column in a report, its words."""

    model: Any
    column: Any
    owner: Any
    threshold: site_settings.Number
    name: str
    # "Рецепт «…» скрыт" and the like.
    hidden_notice: str


KINDS = {
    RECIPE: Kind(
        Recipe,
        Report.recipe_id,
        Recipe.author_id,
        site_settings.REPORT_THRESHOLD_RECIPE,
        "рецепт",
        "Рецепт «{title}» скрыт после жалоб и ждёт проверки модератора.",
    ),
    POST: Kind(
        Post,
        Report.post_id,
        Post.author_id,
        site_settings.REPORT_THRESHOLD_POST,
        "пост",
        "Ваш пост «{title}» скрыт после жалоб и ждёт проверки модератора.",
    ),
    COMMENT: Kind(
        Comment,
        Report.comment_id,
        Comment.author_id,
        site_settings.REPORT_THRESHOLD_COMMENT,
        "комментарий",
        "Ваш комментарий «{title}» скрыт после жалоб и ждёт проверки модератора.",
    ),
    SNAP: Kind(
        Snap,
        Report.snap_id,
        Snap.author_id,
        site_settings.REPORT_THRESHOLD_COMMENT,
        "снимок",
        "Ваше фото блюда «{title}» скрыто после жалоб и ждёт проверки модератора.",
    ),
    PROFILE: Kind(
        User,
        Report.profile_id,
        User.id,
        site_settings.REPORT_THRESHOLD_PROFILE,
        "профиль",
        "Ваш профиль скрыт после жалоб: пока видно только ник. Ждём решения модератора.",
    ),
}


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


async def has_reported(
    db: AsyncSession, target_id: int, user_id: int, target_type: str = RECIPE
) -> bool:
    column = KINDS[target_type].column
    found = await db.scalar(select(Report.id).where(column == target_id, Report.user_id == user_id))
    return found is not None


async def author_of(db: AsyncSession, recipe_id: int) -> int | None:
    return await db.scalar(select(Recipe.author_id).where(Recipe.id == recipe_id))


async def may_report(
    db: AsyncSession, viewer: User | None, target_type: str, target_id: int, owner_id: int | None
) -> bool:
    """A confirmed reader who is not the owner and has not reported it yet."""
    return (
        viewer is not None
        and viewer.email_confirmed_at is not None
        and owner_id != viewer.id
        and not await has_reported(db, target_id, viewer.id, target_type)
    )


async def _title(db: AsyncSession, target_type: str, target: Any) -> str:
    if target_type == RECIPE:
        title = await db.scalar(
            select(RecipeRevision.title).where(RecipeRevision.id == target.published_revision_id)
        )
        return (title or "")[:80]
    if target_type == SNAP and not target.text:
        title = await db.scalar(
            select(RecipeRevision.title)
            .join(Recipe, Recipe.published_revision_id == RecipeRevision.id)
            .where(Recipe.id == target.recipe_id)
        )
        return (title or "")[:80]
    if target_type in (POST, COMMENT, SNAP):
        text = " ".join(str(target.text).split())
        return text[:60] + ("…" if len(text) > 60 else "")
    return f"@{target.handle}"


def _is_shown(target_type: str, target: Any) -> bool:
    if target_type == RECIPE:
        return not target.hidden and target.published_revision_id is not None
    return not target.hidden


async def file(
    db: AsyncSession,
    target_id: int,
    user_id: int,
    reason: str,
    comment: str = "",
    target_type: str = RECIPE,
    avatars: Any = None,
) -> bool:
    """Record one complaint. Returns True when it hid the thing."""
    kind = KINDS[target_type]
    if reason not in reasons_for(target_type):
        raise ReportError("Выберите причину жалобы из списка.")
    comment = " ".join(comment.split())
    if len(comment) > MAX_COMMENT or not comment.isprintable():
        raise ReportError(f"Описание жалобы не длиннее {MAX_COMMENT} символов.")
    target = await db.scalar(select(kind.model).where(kind.model.id == target_id).with_for_update())
    if target is None or not _is_shown(target_type, target):
        raise ReportError("Жаловаться не на что.")
    owner = target.id if target_type == PROFILE else target.author_id
    if owner == user_id:
        raise ReportError(f"Нельзя жаловаться на свой {kind.name}.", forbidden=True)
    if await has_reported(db, target_id, user_id, target_type):
        raise ReportError(f"Вы уже жаловались на этот {kind.name}.", conflict=True)
    db.add(
        Report(
            user_id=user_id,
            target_type=target_type,
            reason_code=reason,
            comment=comment or None,
            **{kind.column.key: target_id},
        )
    )
    try:
        await db.flush()
    except IntegrityError as error:
        await db.rollback()
        raise ReportError(f"Вы уже жаловались на этот {kind.name}.", conflict=True) from error
    limit = await site_settings.get_number(db, kind.threshold)
    count = await db.scalar(
        select(func.count())
        .select_from(Report)
        .where(kind.column == target_id, Report.resolved_at.is_(None))
    )
    hide = (count or 0) >= limit
    old_avatar = None
    if hide:
        target.hidden = True
        if target_type == PROFILE and target.avatar_key:
            # The picture goes at once: it may be what people complained about.
            old_avatar, target.avatar_key = target.avatar_key, None
        title = await _title(db, target_type, target)
        notifications.add(db, owner, kind.hidden_notice.format(title=title), None)
    await db.commit()
    if old_avatar and avatars is not None:
        await pictures.remove(avatars, old_avatar)
    return hide


@dataclass
class Reported:
    target_type: str
    target_id: int
    title: str
    link: str
    reasons: list[str]


async def _link(db: AsyncSession, target_type: str, target: Any) -> str:
    if target_type == RECIPE:
        return f"/recipe/{target.slug}/" if target.slug else ""
    if target_type == POST:
        return f"/p/{target.id}"
    if target_type == COMMENT:
        if target.post_id is not None:
            return f"/p/{target.post_id}#comment-{target.id}"
        slug = await db.scalar(select(Recipe.slug).where(Recipe.id == target.recipe_id))
        return f"/recipe/{slug}/#comment-{target.id}" if slug else ""
    if target_type == SNAP:
        slug = await db.scalar(select(Recipe.slug).where(Recipe.id == target.recipe_id))
        return f"/recipe/{slug}/?tab=cooked" if slug else ""
    return f"/u/{target.handle}"


async def hidden_queue(db: AsyncSession) -> list[Reported]:
    """Hidden things with complaints nobody has looked at yet, oldest first."""
    rows = await db.execute(
        select(
            Report.target_type,
            Report.recipe_id,
            Report.post_id,
            Report.profile_id,
            Report.comment_id,
            Report.snap_id,
        )
        .where(Report.resolved_at.is_(None))
        .group_by(
            Report.target_type,
            Report.recipe_id,
            Report.post_id,
            Report.profile_id,
            Report.comment_id,
            Report.snap_id,
        )
        .order_by(func.min(Report.created_at))
        .limit(200)
    )
    queue = []
    for target_type, *ids in rows:
        kind = KINDS[target_type]
        target_id = next(i for i in ids if i is not None)
        target = await db.get(kind.model, target_id)
        if target is None or not target.hidden:
            continue
        reasons = [
            f"{REASONS.get(code, code)}: {comment}" if comment else REASONS.get(code, code)
            for code, comment in await db.execute(
                select(Report.reason_code, Report.comment)
                .where(kind.column == target_id, Report.resolved_at.is_(None))
                .order_by(Report.id)
            )
        ]
        title = await _title(db, target_type, target)
        link = await _link(db, target_type, target)
        queue.append(Reported(target_type, target_id, title, link, reasons))
    return queue


async def decide(
    db: AsyncSession, moderator_id: int, target_id: int, restore: bool, target_type: str = RECIPE
) -> None:
    """Close the complaints; the thing is shown again or stays hidden."""
    kind = KINDS[target_type]
    target = await db.scalar(select(kind.model).where(kind.model.id == target_id).with_for_update())
    open_reports = (
        await db.scalar(
            select(func.count())
            .select_from(Report)
            .where(kind.column == target_id, Report.resolved_at.is_(None))
        )
        or 0
    )
    if target is None or not target.hidden or not open_reports:
        raise ReportError("Решение уже принято.", conflict=True)
    await db.execute(
        update(Report)
        .where(kind.column == target_id, Report.resolved_at.is_(None))
        .values(resolved_at=sql.now())
    )
    target.hidden = not restore
    audit.record(
        db,
        moderator_id,
        "moderation.restored" if restore else "moderation.kept_hidden",
        f"{target_type}:{target_id}",
        {"reports": open_reports},
    )
    await db.commit()
