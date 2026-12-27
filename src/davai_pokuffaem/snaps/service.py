"""The photos under a recipe: those added to «Я приготовил» and those of posts about it.

Whoever may see the recipe sees them, except that photos of a closed profile are for its
followers. A post counts when it is about this recipe alone: otherwise its photo may be of
another dish.
"""

import re
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Row, delete, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core import notifications
from davai_pokuffaem.core.storage import Storage, StorageError
from davai_pokuffaem.moderation import filters
from davai_pokuffaem.moderation.models import Report
from davai_pokuffaem.people import follows
from davai_pokuffaem.people import service as people
from davai_pokuffaem.recipes import cooked, photos
from davai_pokuffaem.recipes.models import Recipe
from davai_pokuffaem.snaps.models import Snap, SnapLike
from davai_pokuffaem.talk import service as talk

MAX_TEXT = 300
PAGE = 12
_AFTER = re.compile(r"(\d{1,16})\.(snap|post)\.(\d{1,9})")


class SnapError(Exception):
    """Says to the person why the photo was not added."""


# The first photo of each post that is about one recipe.
POST_PHOTOS = """
SELECT 'post' AS kind, p.id, p.author_id, pr.recipe_id, f.key, p.text, p.like_count,
       p.created_at, f.width, f.height
  FROM post p JOIN post_recipe pr ON pr.post_id = p.id
  JOIN post_photo f ON f.post_id = p.id
   AND f.position = (SELECT min(position) FROM post_photo WHERE post_id = p.id)
 WHERE NOT p.hidden AND NOT EXISTS (SELECT 1 FROM post_recipe o
        WHERE o.post_id = p.id AND o.recipe_id <> pr.recipe_id)"""
SNAP_PHOTOS = """
SELECT 'snap' AS kind, s.id, s.author_id, s.recipe_id, s.photo_key AS key, s.text, s.like_count,
       s.created_at, s.width, s.height
  FROM snap s WHERE NOT s.hidden"""

_SEEN = f"""
  FROM ({SNAP_PHOTOS} AND s.recipe_id = :recipe
        UNION ALL {POST_PHOTOS} AND pr.recipe_id = :recipe) g
  JOIN "user" u ON u.id = g.author_id
 WHERE NOT u.hidden AND (NOT u.closed OR u.id = :viewer OR EXISTS (
        SELECT 1 FROM follow f WHERE f.follower_id = :viewer AND f.followee_id = u.id
           AND f.status = 'active'))"""  # noqa: S608 (only constants)
_COUNT = text(f"SELECT count(*) {_SEEN}")


def _liked(who: str, name: str) -> str:
    return (
        f"CASE g.kind WHEN 'snap' THEN EXISTS (SELECT 1 FROM snap_like l"  # noqa: S608
        f" WHERE l.snap_id = g.id AND l.user_id = {who})"
        f" ELSE EXISTS (SELECT 1 FROM post_like l WHERE l.post_id = g.id AND l.user_id = {who})"
        f" END AS {name}"
    )


_MOMENT = "(extract(epoch FROM g.created_at) * 1000000)::bigint"
_ITEMS = text(
    f"SELECT g.*, {_MOMENT} AS moment, {_liked(':viewer', 'liked')},"
    f" {_liked(':owner', 'pleased')} {_SEEN}"
    " AND (CAST(:moment AS bigint) = 0"
    f" OR ({_MOMENT}, g.kind, g.id) < (CAST(:moment AS bigint), :kind, :id))"
    " ORDER BY g.created_at DESC, g.kind DESC, g.id DESC LIMIT :limit"
)


@dataclass
class Shown:
    kind: str
    id: int
    author: people.Face
    text: str
    photo: str
    # For a look at the whole of it.
    large: str
    width: int
    height: int
    likes: int
    liked: bool
    # The author of the recipe has liked it: thanks both ways.
    liked_by_author: bool
    created_at: datetime
    can_delete: bool
    can_report: bool


@dataclass
class Gallery:
    count: int
    items: list[Shown]
    # Where the next page begins; empty on the last one.
    next: str
    can_add: bool


async def _reported(db: AsyncSession, viewer_id: int, snap_ids: list[int]) -> set[int | None]:
    return set(
        await db.scalars(
            select(Report.snap_id).where(Report.user_id == viewer_id, Report.snap_id.in_(snap_ids))
        )
    )


async def may_add(db: AsyncSession, user_id: int, recipe_id: int) -> bool:
    """One photo for each time the dish was cooked, whenever that was."""
    have = await db.scalar(
        select(func.count()).where(Snap.author_id == user_id, Snap.recipe_id == recipe_id)
    )
    return (have or 0) < (await cooked.state(db, user_id, recipe_id)).times


async def gallery(
    db: AsyncSession,
    storage: Storage,
    avatars: Storage,
    target: talk.Target,
    viewer: User | None,
    after: str = "",
) -> Gallery:
    viewer_id = viewer.id if viewer else 0
    confirmed = viewer is not None and viewer.email_confirmed_at is not None
    params: dict[str, object] = {"recipe": target.id, "viewer": viewer_id}
    count = await db.scalar(_COUNT, params) or 0
    match = _AFTER.fullmatch(after)
    params |= {
        "owner": target.owner_id or 0,
        "moment": int(match[1]) if match else 0,
        "kind": match[2] if match else "",
        "id": int(match[3]) if match else 0,
        "limit": PAGE + 1,
    }
    rows = list((await db.execute(_ITEMS, params)).all())
    more, rows = len(rows) > PAGE, rows[:PAGE]
    faces = {
        user.id: people.face(user, avatars)
        for user in await db.scalars(select(User).where(User.id.in_({r.author_id for r in rows})))
    }
    told = await _reported(db, viewer_id, [r.id for r in rows if r.kind == "snap"])

    def shown(row: Row[tuple[object, ...]]) -> Shown:
        own = row.author_id == viewer_id
        snap = row.kind == "snap"
        return Shown(
            kind=row.kind,
            id=row.id,
            author=faces[row.author_id],
            text=row.text,
            photo=photos.url(storage, row.key, "m"),
            large=photos.url(storage, row.key, "l"),
            width=row.width,
            height=row.height,
            likes=row.like_count,
            liked=row.liked,
            liked_by_author=row.pleased and row.author_id != target.owner_id,
            created_at=row.created_at,
            # A post is deleted and reported on its own page.
            can_delete=own and snap,
            can_report=confirmed and snap and not own and row.id not in told,
        )

    last = rows[-1] if rows else None
    return Gallery(
        count=count,
        items=[shown(row) for row in rows],
        next=f"{last.moment}.{last.kind}.{last.id}" if more and last else "",
        can_add=confirmed and await may_add(db, viewer_id, target.id),
    )


def clean(value: str) -> str:
    words = "\n".join(" ".join(line.split()) for line in value.strip().splitlines()).strip()
    if len(words) > MAX_TEXT:
        raise SnapError(f"Не длиннее {MAX_TEXT} символов.")
    if words and (problems := filters.check({"text": words})):
        raise SnapError(f"Текст не опубликован: {problems[0].reason}.")
    return words


async def add(
    db: AsyncSession, storage: Storage, user: User, target: talk.Target, words: str, photo: bytes
) -> int:
    words = clean(words)
    if not photo:
        raise SnapError("Приложите фото блюда.")
    # Two sent at the same moment: the second waits here and then sees the first.
    await db.execute(select(func.pg_advisory_xact_lock(user.id, target.id)))
    if not await may_add(db, user.id, target.id):
        raise SnapError(
            "Сначала отметьте «Я приготовил»: к каждой готовке можно приложить одно фото."
        )
    try:
        stored = await photos.store(storage, photo)
    except photos.PhotoError as error:
        raise SnapError(str(error)) from None
    except StorageError:
        raise SnapError("Не удалось сохранить фото, попробуйте позже.") from None
    snap = Snap(
        author_id=user.id,
        recipe_id=target.id,
        photo_key=stored.key,
        width=stored.width,
        height=stored.height,
        text=words,
    )
    db.add(snap)
    await db.flush()
    # The author is not called to look at what is closed to them.
    if await follows.may_see_closed(db, user, target.owner_id):
        said = f": {talk.quote(words)}" if words else ""
        await notifications.tell(
            db,
            target.owner_id,
            user.id,
            notifications.SNAP,
            f"@{user.handle} готовит по вашему рецепту {target.title} и показывает фото{said}.",
            _link(target.link, snap.id),
            snap_id=snap.id,
        )
    await db.commit()
    return snap.id


def _link(recipe: str, snap_id: int) -> str:
    return f"{recipe}?tab=cooked#snap-{snap_id}"


async def find(db: AsyncSession, snap_id: int, viewer: User) -> tuple[Snap, talk.Target] | None:
    """A photo this person may see, with its recipe."""
    snap = await db.get(Snap, snap_id)
    if snap is None or snap.hidden:
        return None
    author = await db.get_one(User, snap.author_id)
    slug = await db.scalar(select(Recipe.slug).where(Recipe.id == snap.recipe_id))
    target = await talk.recipe(db, slug, viewer.id) if slug else None
    if target is None or author.hidden or not await follows.may_see_closed(db, author, viewer.id):
        return None
    return snap, target


async def like(db: AsyncSession, user: User, snap: Snap, target: talk.Target) -> None:
    added = await db.scalar(
        insert(SnapLike)
        .values(user_id=user.id, snap_id=snap.id)
        .on_conflict_do_nothing()
        .returning(SnapLike.user_id)
    )
    if added is not None:
        by_author = user.id == target.owner_id
        await notifications.tell(
            db,
            snap.author_id,
            user.id,
            notifications.SNAP_LIKE,
            f"Автору рецепта {target.title} понравилось ваше фото."
            if by_author
            else f"@{user.handle} ставит лайк вашему фото блюда {target.title}.",
            _link(target.link, snap.id),
            snap_id=snap.id,
        )
    await db.commit()


async def unlike(db: AsyncSession, user: User, snap: Snap) -> None:
    await db.execute(
        delete(SnapLike).where(SnapLike.user_id == user.id, SnapLike.snap_id == snap.id)
    )
    await notifications.withdraw(db, user.id, notifications.SNAP_LIKE, snap_id=snap.id)
    await db.commit()


async def remove(db: AsyncSession, storage: Storage, user_id: int, snap_id: int) -> bool:
    """Its owner alone: a photo that came out badly is not for others to take away."""
    snap = await db.get(Snap, snap_id)
    if snap is None or snap.author_id != user_id:
        return False
    key = snap.photo_key
    await db.delete(snap)
    await db.commit()
    await photos.remove(storage, key)
    return True


async def keys_of(db: AsyncSession, user_id: int) -> set[str]:
    return set(await db.scalars(select(Snap.photo_key).where(Snap.author_id == user_id)))


async def exported(db: AsyncSession, user_id: int) -> list[dict[str, str]]:
    rows = await db.execute(
        select(Snap, Recipe.slug)
        .join(Recipe, Recipe.id == Snap.recipe_id)
        .where(Snap.author_id == user_id)
        .order_by(Snap.id)
    )
    return [
        {
            "recipe": slug or "",
            "text": snap.text,
            "photo": photos.object_key(snap.photo_key, "l"),
            "created_at": snap.created_at.isoformat(),
        }
        for snap, slug in rows
    ]
