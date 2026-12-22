"""Profiles: what others see of a person, the settings of one's own, the search for people."""

from dataclasses import dataclass

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core.storage import Storage
from davai_pokuffaem.people import avatars, handles
from davai_pokuffaem.people.models import ACTIVE, PENDING, Follow
from davai_pokuffaem.recipes.models import Recipe

DEFAULT_AVATARS = 16
NAME_LIMIT = 50
BIO_LIMIT = 300
SEARCH_LIMIT = 30


class ProfileError(Exception):
    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__(errors)
        self.errors = errors


@dataclass(frozen=True)
class Face:
    """How a person is shown next to what they made: in lists, cards and comments."""

    id: int
    handle: str
    name: str
    avatar: str | None
    default_avatar: int


@dataclass(frozen=True)
class ProfileForm:
    handle: str
    display_name: str
    bio: str
    closed: bool
    default_avatar: str


def face(user: User, storage: Storage) -> Face:
    """A profile hidden after reports keeps only its nickname and a drawn picture."""
    shown = not user.hidden
    return Face(
        id=user.id,
        handle=user.handle,
        name=(user.display_name if shown else None) or user.handle,
        avatar=avatars.url(storage, user.avatar_key) if user.avatar_key and shown else None,
        default_avatar=user.default_avatar,
    )


async def by_handle(db: AsyncSession, handle: str) -> User | None:
    return await db.scalar(select(User).where(User.handle == handles.normalize(handle)))


async def recipe_count(db: AsyncSession, user_id: int) -> int:
    return (
        await db.scalar(
            select(func.count()).where(
                Recipe.author_id == user_id,
                Recipe.published_revision_id.is_not(None),
                Recipe.hidden.is_(False),
                Recipe.visibility != "hidden",
            )
        )
        or 0
    )


def form_of(user: User) -> ProfileForm:
    return ProfileForm(
        handle=user.handle,
        display_name=user.display_name or "",
        bio=user.bio or "",
        closed=user.closed,
        default_avatar=str(user.default_avatar),
    )


async def save(db: AsyncSession, user: User, form: ProfileForm) -> None:
    errors: dict[str, str] = {}
    handle = handles.normalize(form.handle)
    try:
        # A nickname given before the rules (or by the site) is kept as it is.
        if handle != user.handle:
            handle = handles.check(handle)
        if await handles.taken(db, handle, other_than=user.id):
            errors["handle"] = "Этот ник занят, выберите другой."
    except handles.HandleError as error:
        errors["handle"] = str(error)
    name = " ".join(form.display_name.split())
    if len(name) > NAME_LIMIT:
        errors["display_name"] = f"Имя не длиннее {NAME_LIMIT} символов."
    bio = form.bio.strip()
    if len(bio) > BIO_LIMIT:
        errors["bio"] = f"Не длиннее {BIO_LIMIT} символов."
    picture = int(form.default_avatar) if form.default_avatar.isdigit() else 0
    if not 1 <= picture <= DEFAULT_AVATARS:
        errors["default_avatar"] = "Выберите одну из картинок."
    if errors:
        raise ProfileError(errors)
    if user.closed and not form.closed:
        # A profile that is no longer closed lets in everyone who asked.
        await db.execute(
            update(Follow)
            .where(Follow.followee_id == user.id, Follow.status == PENDING)
            .values(status=ACTIVE)
        )
    user.handle, user.display_name, user.bio = handle, name or None, bio or None
    user.closed, user.default_avatar = form.closed, picture
    await db.commit()


async def set_avatar(db: AsyncSession, storage: Storage, user: User, data: bytes) -> None:
    """Store the new picture first; the old one goes only when the new one is in place."""
    key = await avatars.store(storage, data)
    old, user.avatar_key = user.avatar_key, key
    await db.commit()
    if old:
        await avatars.remove(storage, old)


async def drop_avatar(db: AsyncSession, storage: Storage, user: User) -> None:
    """Back to the drawn picture: on the owner's wish or by moderation."""
    old, user.avatar_key = user.avatar_key, None
    await db.commit()
    if old:
        await avatars.remove(storage, old)


async def search(db: AsyncSession, storage: Storage, query: str) -> list[Face]:
    """People by the start of the nickname or a part of the name."""
    query = " ".join(query.split())[:50]
    if not query:
        return []
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    people = await db.scalars(
        select(User)
        .where(
            or_(
                User.handle.like(handles.normalize(escaped) + "%"),
                User.display_name.ilike("%" + escaped + "%"),
            )
        )
        .order_by(func.length(User.handle), User.id)
        .limit(SEARCH_LIMIT)
    )
    return [face(person, storage) for person in people]
