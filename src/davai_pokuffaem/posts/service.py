"""Writing, editing and showing posts."""

import re
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import ColumnElement, delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core import notifications
from davai_pokuffaem.core.storage import Storage, StorageError
from davai_pokuffaem.moderation import filters
from davai_pokuffaem.people import follows, visibility
from davai_pokuffaem.people import service as people
from davai_pokuffaem.posts.models import Post, PostPhoto, PostRecipe
from davai_pokuffaem.recipes import photos
from davai_pokuffaem.recipes.models import Recipe, RecipePhoto, RecipeRevision
from davai_pokuffaem.talk.models import PostLike

MAX_TEXT = 3000
MAX_PHOTOS = 4
# A day of meals or a comparison: a post is about three recipes at most.
MAX_RECIPES = 3
PAGE = 20
# A link to a recipe of this site, full or from the root: it becomes the block under the text.
RECIPE_LINK = re.compile(r"(?:https?://[^\s/]+)?/recipe/([a-z0-9-]{1,64})/?(?=[\s.,;:!?)]|$)")


class PostError(Exception):
    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__(errors)
        self.errors = errors


@dataclass
class Draft:
    text: str = ""
    # Links or addresses of the recipes, in the order chosen.
    recipes: list[str] = field(default_factory=list)
    comments_enabled: bool = True


@dataclass(frozen=True)
class Attached:
    """The block of a recipe: a photo on the left, the title and the description."""

    slug: str
    title: str
    description: str
    photo: str | None


@dataclass
class Shown:
    id: int
    author: people.Face
    text: str
    created_at: datetime
    edited: bool
    photos: list[str] = field(default_factory=list)
    recipes: list[Attached] = field(default_factory=list)
    comments_enabled: bool = True
    own: bool = False
    likes: int = 0
    comments: int = 0
    views: int = 0
    # The reader's own like, so that the card can take it back.
    liked: bool = False


def _cut_links(text: str) -> tuple[str, list[str]]:
    """The text without links to recipes, and the slugs of them in order."""
    found = [match[1] for match in RECIPE_LINK.finditer(text)]
    stripped = RECIPE_LINK.sub("", text)
    stripped = "\n".join(" ".join(line.split()) for line in stripped.splitlines()).strip()
    return stripped, found


def slug_of(address: str) -> str:
    """The slug from a link, an address from the root or the slug itself."""
    return address.strip().strip("/").rpartition("/")[2]


def slugs_of(draft: Draft, linked: list[str] | None = None) -> list[str]:
    """The recipes chosen in the form, then those linked in the text, each once."""
    seen: list[str] = []
    for slug in [*(slug_of(a) for a in draft.recipes), *(linked or [])]:
        if slug and slug not in seen:
            seen.append(slug)
    return seen


async def recipe_by_slug(db: AsyncSession, slug: str, viewer_id: int) -> Recipe | None:
    """A published recipe the author may see: only those can be written about."""
    recipe = await db.scalar(
        select(Recipe).where(
            Recipe.slug == slug,
            Recipe.hidden.is_(False),
            Recipe.published_revision_id.is_not(None),
        )
    )
    if recipe is None or not await visibility.can_see(
        db, recipe.visibility, recipe.author_id, viewer_id
    ):
        return None
    return recipe


async def _check(db: AsyncSession, author: User, draft: Draft) -> tuple[str, list[Recipe]]:
    text, linked = _cut_links(draft.text)
    errors: dict[str, str] = {}
    slugs = slugs_of(draft, linked)
    recipes: list[Recipe] = []
    if len(slugs) > MAX_RECIPES:
        errors["recipe"] = f"К посту можно прикрепить не больше {MAX_RECIPES} рецептов."
    else:
        for slug in slugs:
            recipe = await recipe_by_slug(db, slug, author.id)
            if recipe is None:
                errors["recipe"] = "Такого рецепта нет или он вам не виден."
                break
            recipes.append(recipe)
    if len(text) > MAX_TEXT:
        errors["text"] = f"Не длиннее {MAX_TEXT} символов."
    elif not text and not slugs:
        errors["text"] = "Напишите что-нибудь или прикрепите рецепт."
    elif problems := filters.check({"text": text}):
        errors["text"] = f"Текст не опубликован: {problems[0].reason}."
    if errors:
        raise PostError(errors)
    return text, recipes


async def recipes_of(db: AsyncSession, post_ids: list[int]) -> dict[int, list[int]]:
    """The recipes of each post, in their order."""
    found: dict[int, list[int]] = {}
    for post_id, recipe_id in await db.execute(
        select(PostRecipe.post_id, PostRecipe.recipe_id)
        .where(PostRecipe.post_id.in_(post_ids))
        .order_by(PostRecipe.post_id, PostRecipe.position)
    ):
        found.setdefault(post_id, []).append(recipe_id)
    return found


async def _attach(db: AsyncSession, author: User, post: Post, recipes: list[Recipe]) -> None:
    """Put these recipes on the post in order; the authors of new ones are told."""
    before = set((await recipes_of(db, [post.id])).get(post.id, []))
    await db.execute(delete(PostRecipe).where(PostRecipe.post_id == post.id))
    for position, recipe in enumerate(recipes):
        db.add(PostRecipe(post_id=post.id, position=position, recipe_id=recipe.id))
    await _tell_about_recipes(db, author, post, [r for r in recipes if r.id not in before])


def _named(titles: list[str]) -> str:
    """«А», «Б» и «В»."""
    quoted = [f"«{title}»" for title in titles]
    return quoted[0] if len(quoted) == 1 else ", ".join(quoted[:-1]) + " и " + quoted[-1]


async def _tell_about_recipes(
    db: AsyncSession, author: User, post: Post, recipes: list[Recipe]
) -> None:
    """One notice to each author of these recipes, naming all of theirs in the post."""
    if not recipes:
        return
    rows = await db.execute(
        select(RecipeRevision.id, RecipeRevision.title).where(
            RecipeRevision.id.in_([r.published_revision_id for r in recipes])
        )
    )
    titles: dict[int, str] = {}
    for revision_id, title in rows:
        titles[revision_id] = title
    # A recipe whose author left the site has nobody to tell; notifications skip None.
    by_author: dict[int | None, list[str]] = {}
    for recipe in recipes:
        title = titles.get(recipe.published_revision_id or 0, "")
        by_author.setdefault(recipe.author_id, []).append(title)
    for owner_id, named in by_author.items():
        which = "вашем рецепте" if len(named) == 1 else "ваших рецептах"
        await notifications.tell(
            db,
            owner_id,
            author.id,
            notifications.RECIPE_IN_POST,
            f"@{author.handle} пишет о {which} {_named(named)}.",
            f"/p/{post.id}",
            post_id=post.id,
        )


async def create(
    db: AsyncSession, storage: Storage, author: User, draft: Draft, files: list[bytes]
) -> int:
    """Publish at once: only the stop filter stands before it. Photos are checked first."""
    text, recipes = await _check(db, author, draft)
    if len(files) > MAX_PHOTOS:
        raise PostError({"photos": f"Не больше {MAX_PHOTOS} фото."})
    stored: list[photos.Stored] = []
    try:
        for data in files:
            stored.append(await photos.store(storage, data))
    except (photos.PhotoError, StorageError) as error:
        for done in stored:
            await photos.remove(storage, done.key)
        if isinstance(error, StorageError):
            raise
        raise PostError({"photos": str(error)}) from None
    post = Post(
        author_id=author.id,
        text=text,
        comments_enabled=draft.comments_enabled,
    )
    db.add(post)
    await db.flush()
    for position, photo in enumerate(stored):
        db.add(
            PostPhoto(
                post_id=post.id,
                position=position,
                key=photo.key,
                width=photo.width,
                height=photo.height,
            )
        )
    await _attach(db, author, post, recipes)
    await db.commit()
    return post.id


async def edit(db: AsyncSession, author: User, post: Post, draft: Draft) -> None:
    """The text, the recipes and whether comments are open; photos stay as they are."""
    text, recipes = await _check(db, author, draft)
    post.text = text
    post.comments_enabled = draft.comments_enabled
    post.edited_at = func.now()
    await _attach(db, author, post, recipes)
    await db.commit()


async def remove(db: AsyncSession, storage: Storage, post: Post) -> None:
    keys = list(await db.scalars(select(PostPhoto.key).where(PostPhoto.post_id == post.id)))
    await db.execute(delete(Post).where(Post.id == post.id))
    await db.commit()
    for key in keys:
        await photos.remove(storage, key)


async def may_see(db: AsyncSession, post: Post, author: User, viewer_id: int | None) -> bool:
    """A post of a closed profile is for its approved followers; a hidden one for nobody."""
    if post.hidden or author.hidden:
        return False
    return await follows.may_see_closed(db, author, viewer_id)


FOUND_LIMIT = 15


@dataclass(frozen=True)
class Found:
    """A recipe offered to attach to a post: its block and whose it is."""

    recipe: Attached
    author: str


def _plain(column: ColumnElement[str] | InstrumentedAttribute[str]) -> ColumnElement[str]:
    """Lower case with ё read as е, so that «запеченная» finds «Запечённая»."""
    return func.replace(func.lower(column), "ё", "е")


async def find_recipes(
    db: AsyncSession, storage: Storage, query: str, viewer_id: int
) -> list[Found]:
    """Published recipes the viewer may see whose title holds the query, most liked first."""
    query = " ".join(query.split())[:100]
    if not query:
        return []
    # A link or an address names one recipe: the same as in the field of the form.
    slug = query.strip("/").rpartition("/")[2]
    if re.fullmatch(r"[a-z0-9-]+", slug) and (by_slug := await recipe_by_slug(db, slug, viewer_id)):
        author = await db.scalar(select(User.handle).where(User.id == by_slug.author_id))
        block = (await attached(db, storage, {by_slug.id}, viewer_id)).get(by_slug.id)
        if block is not None and author is not None:
            return [Found(block, author)]
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    rows = await db.execute(
        select(Recipe.id, User.handle)
        .join(RecipeRevision, RecipeRevision.id == Recipe.published_revision_id)
        .join(User, User.id == Recipe.author_id)
        .where(
            Recipe.hidden.is_(False),
            Recipe.slug.is_not(None),
            _plain(RecipeRevision.title).like("%" + escaped.lower().replace("ё", "е") + "%"),
            text(visibility.visible_sql("recipe", ":viewer")).bindparams(viewer=viewer_id),
        )
        .order_by(Recipe.like_count.desc(), Recipe.view_count.desc(), Recipe.id.desc())
        .limit(FOUND_LIMIT)
    )
    authors = {recipe_id: handle for recipe_id, handle in rows}
    blocks = await attached(db, storage, set(authors), viewer_id)
    return [Found(blocks[i], authors[i]) for i in authors if i in blocks]


async def attached(
    db: AsyncSession, storage: Storage, recipe_ids: set[int], viewer_id: int | None
) -> dict[int, Attached]:
    """The blocks of these recipes, only of those the viewer may see."""
    if not recipe_ids:
        return {}
    rows = await db.execute(
        select(Recipe, RecipeRevision.title, RecipeRevision.description)
        .join(RecipeRevision, RecipeRevision.id == Recipe.published_revision_id)
        .where(Recipe.id.in_(recipe_ids), Recipe.hidden.is_(False), Recipe.slug.is_not(None))
    )
    found = {}
    for recipe, title, description in rows:
        if not await visibility.can_see(db, recipe.visibility, recipe.author_id, viewer_id):
            continue
        key = await db.scalar(
            select(RecipePhoto.key)
            .where(RecipePhoto.revision_id == recipe.published_revision_id)
            .order_by(RecipePhoto.position)
            .limit(1)
        )
        found[recipe.id] = Attached(
            slug=recipe.slug or "",
            title=title,
            description=(description or "")[:200],
            photo=photos.url(storage, key, "s") if key else None,
        )
    return found


async def shown(
    db: AsyncSession,
    storage: Storage,
    avatars: Storage,
    rows: list[tuple[Post, User]],
    viewer_id: int | None,
) -> list[Shown]:
    """Posts as a reader sees them, in the order given."""
    ids = [post.id for post, _ in rows]
    pictures: dict[int, list[str]] = {}
    for post_id, key in await db.execute(
        select(PostPhoto.post_id, PostPhoto.key)
        .where(PostPhoto.post_id.in_(ids))
        .order_by(PostPhoto.post_id, PostPhoto.position)
    ):
        pictures.setdefault(post_id, []).append(photos.url(storage, key, "m"))
    attached_ids = await recipes_of(db, ids)
    blocks = await attached(
        db, storage, {i for chosen in attached_ids.values() for i in chosen}, viewer_id
    )
    liked: set[int] = set()
    if viewer_id is not None and ids:
        liked = set(
            await db.scalars(
                select(PostLike.post_id).where(
                    PostLike.user_id == viewer_id, PostLike.post_id.in_(ids)
                )
            )
        )
    return [
        Shown(
            id=post.id,
            author=people.face(author, avatars),
            text=post.text,
            created_at=post.created_at,
            edited=post.edited_at is not None,
            photos=pictures.get(post.id, []),
            recipes=[blocks[i] for i in attached_ids.get(post.id, []) if i in blocks],
            comments_enabled=post.comments_enabled,
            own=viewer_id == author.id,
            likes=post.like_count,
            comments=post.comment_count,
            views=post.view_count,
            liked=post.id in liked,
        )
        for post, author in rows
    ]


async def of_author(
    db: AsyncSession, author: User, before: int | None = None
) -> list[tuple[Post, User]]:
    query = (
        select(Post)
        .where(Post.author_id == author.id, Post.hidden.is_(False))
        .order_by(Post.id.desc())
        .limit(PAGE)
    )
    if before is not None:
        query = query.where(Post.id < before)
    return [(post, author) for post in await db.scalars(query)]
