"""Likes and comments of recipes and posts, and likes of comments.

Only a person who may see the recipe or the post may like or comment on it. Replies go one
level deep: a reply to a reply joins the same thread.
"""

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core import notifications
from davai_pokuffaem.core.storage import Storage
from davai_pokuffaem.moderation import filters
from davai_pokuffaem.moderation.models import Report
from davai_pokuffaem.people import follows, visibility
from davai_pokuffaem.people import service as people
from davai_pokuffaem.posts.models import Post
from davai_pokuffaem.recipes.models import Recipe, RecipeRevision
from davai_pokuffaem.talk.models import Comment, CommentLike, PostLike, RecipeLike

MAX_TEXT = 1000
SHOWN = 300
RECIPE = "recipe"
POST = "post"


class TalkError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class Target:
    """A recipe or a post someone may like or comment on."""

    kind: str
    id: int
    owner_id: int | None
    comments_enabled: bool
    like_count: int
    comment_count: int
    view_count: int
    # Where it is shown, and what to call it in a notice.
    link: str
    title: str

    @property
    def column(self) -> dict[str, int]:
        return {f"{self.kind}_id": self.id}


def quote(text: str, limit: int = 35) -> str:
    """The first words of a text in quotes for a notice, cut at a word: «Очень вкусно…»."""
    text = " ".join(text.split())
    if not text:
        return ""
    if len(text) > limit:
        text = text[: limit + 1].rsplit(" ", 1)[0].rstrip(",.;:!?-—") + "…"
    return f"«{text}»"


def _named(phrase: str, title: str) -> str:
    return f"{phrase} {title}" if title else phrase


async def recipe(db: AsyncSession, slug: str, viewer_id: int | None) -> Target | None:
    row = (
        await db.execute(
            select(Recipe, RecipeRevision.title)
            .join(RecipeRevision, RecipeRevision.id == Recipe.published_revision_id)
            .where(Recipe.slug == slug, Recipe.hidden.is_(False))
        )
    ).first()
    if row is None:
        return None
    found, title = row
    if not await visibility.can_see(db, found.visibility, found.author_id, viewer_id):
        return None
    return Target(
        RECIPE,
        found.id,
        found.author_id,
        found.comments_enabled,
        found.like_count,
        found.comment_count,
        found.view_count,
        f"/recipe/{slug}/",
        f"«{title}»",
    )


async def post(db: AsyncSession, post_id: int, viewer_id: int | None) -> Target | None:
    found = await db.get(Post, post_id)
    author = await db.get(User, found.author_id) if found else None
    if found is None or author is None:
        return None
    if viewer_id != author.id and (
        found.hidden or author.hidden or not await follows.may_see_closed(db, author, viewer_id)
    ):
        return None
    return Target(
        POST,
        found.id,
        found.author_id,
        found.comments_enabled,
        found.like_count,
        found.comment_count,
        found.view_count,
        f"/p/{found.id}",
        quote(found.text),
    )


async def of_comment(db: AsyncSession, comment: Comment, viewer_id: int | None) -> Target | None:
    if comment.recipe_id is not None:
        slug = await db.scalar(select(Recipe.slug).where(Recipe.id == comment.recipe_id))
        return await recipe(db, slug, viewer_id) if slug else None
    return await post(db, comment.post_id or 0, viewer_id)


_LIKES: dict[str, type[RecipeLike] | type[PostLike]] = {RECIPE: RecipeLike, POST: PostLike}


async def like(db: AsyncSession, user: User, target: Target) -> None:
    model = _LIKES[target.kind]
    added = await db.scalar(
        insert(model)
        .values(user_id=user.id, **target.column)
        .on_conflict_do_nothing()
        .returning(model.user_id)
    )
    if added is not None:
        what = _named("вашему рецепту" if target.kind == RECIPE else "вашему посту", target.title)
        await notifications.tell(
            db,
            target.owner_id,
            user.id,
            notifications.RECIPE_LIKE if target.kind == RECIPE else notifications.POST_LIKE,
            f"@{user.handle} ставит лайк {what}.",
            target.link,
            **target.column,
        )
    await db.commit()


async def unlike(db: AsyncSession, user: User, target: Target) -> None:
    model = _LIKES[target.kind]
    column = getattr(model, f"{target.kind}_id")
    await db.execute(delete(model).where(model.user_id == user.id, column == target.id))
    await notifications.withdraw(
        db,
        user.id,
        notifications.RECIPE_LIKE if target.kind == RECIPE else notifications.POST_LIKE,
        **target.column,
    )
    await db.commit()


async def write(
    db: AsyncSession, user: User, target: Target, text: str, reply_to: int | None = None
) -> int:
    """A comment or a reply, after the stop filter."""
    if not target.comments_enabled:
        raise TalkError("Автор закрыл комментарии.")
    text = "\n".join(" ".join(line.split()) for line in text.strip().splitlines()).strip()
    if not text:
        raise TalkError("Напишите комментарий.")
    if len(text) > MAX_TEXT:
        raise TalkError(f"Комментарий не длиннее {MAX_TEXT} символов.")
    if problems := filters.check({"text": text}):
        raise TalkError(f"Комментарий не опубликован: {problems[0].reason}.")
    answered = None
    if reply_to is not None:
        answered = await db.get(Comment, reply_to)
        same_place = answered is not None and (
            (answered.recipe_id, answered.post_id)
            == (target.column.get("recipe_id"), target.column.get("post_id"))
        )
        if answered is None or answered.hidden or not same_place:
            raise TalkError("Комментарий, на который вы отвечаете, удалён.")
    comment = Comment(
        author_id=user.id,
        parent_id=(answered.parent_id or answered.id) if answered else None,
        text=text,
        **target.column,
    )
    db.add(comment)
    await db.flush()
    link = f"{target.link}#comment-{comment.id}"
    if answered is not None:
        await notifications.tell(
            db,
            answered.author_id,
            user.id,
            notifications.REPLY,
            f"@{user.handle} отвечает на ваш комментарий {quote(answered.text)}: {quote(text)}.",
            link,
            comment_id=comment.id,
        )
    # The owner hears of every comment, unless the reply already went to them.
    if answered is None or answered.author_id != target.owner_id:
        what = _named("ваш рецепт" if target.kind == RECIPE else "ваш пост", target.title)
        await notifications.tell(
            db,
            target.owner_id,
            user.id,
            notifications.COMMENT,
            f"@{user.handle} комментирует {what}: {quote(text)}.",
            link,
            comment_id=comment.id,
        )
    await db.commit()
    return comment.id


async def remove(db: AsyncSession, user: User, comment: Comment, target: Target) -> None:
    """Its author or the owner of the recipe or the post removes it, with its replies."""
    if user.id not in (comment.author_id, target.owner_id):
        raise TalkError("Удалить комментарий может его автор или автор записи.")
    await db.execute(delete(Comment).where(Comment.id == comment.id))
    await db.commit()


async def like_comment(db: AsyncSession, user: User, comment: Comment, target: Target) -> None:
    added = await db.scalar(
        insert(CommentLike)
        .values(user_id=user.id, comment_id=comment.id)
        .on_conflict_do_nothing()
        .returning(CommentLike.user_id)
    )
    if added is not None:
        await notifications.tell(
            db,
            comment.author_id,
            user.id,
            notifications.COMMENT_LIKE,
            f"@{user.handle} ставит лайк вашему комментарию {quote(comment.text)}.",
            f"{target.link}#comment-{comment.id}",
            comment_id=comment.id,
        )
    await db.commit()


async def unlike_comment(db: AsyncSession, user: User, comment: Comment) -> None:
    await db.execute(
        delete(CommentLike).where(
            CommentLike.user_id == user.id, CommentLike.comment_id == comment.id
        )
    )
    await notifications.withdraw(db, user.id, notifications.COMMENT_LIKE, comment_id=comment.id)
    await db.commit()


async def set_comments(db: AsyncSession, recipe_id: int, enabled: bool) -> None:
    found = await db.get(Recipe, recipe_id)
    if found is not None:
        found.comments_enabled = enabled
        await db.commit()


@dataclass
class Shown:
    id: int
    author: people.Face
    text: str
    created_at: datetime
    likes: int
    liked: bool
    can_delete: bool
    can_report: bool
    replies: list[Shown] = field(default_factory=list)


@dataclass
class Talk:
    """Everything under a recipe or a post: the likes and the comments."""

    kind: str
    likes: int
    views: int
    liked: bool
    comments_enabled: bool
    count: int
    comments: list[Shown]
    can_write: bool


async def talk(db: AsyncSession, avatars: Storage, target: Target, viewer: User | None) -> Talk:
    viewer_id = viewer.id if viewer else None
    confirmed = viewer is not None and viewer.email_confirmed_at is not None
    liked = False
    if viewer_id is not None:
        model = _LIKES[target.kind]
        column = getattr(model, f"{target.kind}_id")
        liked = (
            await db.scalar(
                select(model.user_id).where(model.user_id == viewer_id, column == target.id)
            )
            is not None
        )
    comments: list[Shown] = []
    if target.comments_enabled:
        place = getattr(Comment, f"{target.kind}_id")
        rows = (
            await db.execute(
                select(Comment, User)
                .join(User, User.id == Comment.author_id)
                .where(place == target.id, Comment.hidden.is_(False))
                .order_by(Comment.id)
                .limit(SHOWN)
            )
        ).all()
        mine: set[int] = set()
        reported: set[int] = set()
        if viewer_id is not None and rows:
            ids = [comment.id for comment, _ in rows]
            mine = set(
                await db.scalars(
                    select(CommentLike.comment_id).where(
                        CommentLike.user_id == viewer_id, CommentLike.comment_id.in_(ids)
                    )
                )
            )

            reported = set(
                await db.scalars(
                    select(Report.comment_id).where(
                        Report.user_id == viewer_id, Report.comment_id.in_(ids)
                    )
                )
            )
        threads: dict[int, Shown] = {}
        for comment, author in rows:
            shown = Shown(
                id=comment.id,
                author=people.face(author, avatars),
                text=comment.text,
                created_at=comment.created_at,
                likes=comment.like_count,
                liked=comment.id in mine,
                can_delete=viewer_id is not None and viewer_id in (author.id, target.owner_id),
                can_report=confirmed and viewer_id != author.id and comment.id not in reported,
            )
            if comment.parent_id is None:
                threads[comment.id] = shown
                comments.append(shown)
            elif comment.parent_id in threads:
                threads[comment.parent_id].replies.append(shown)
    return Talk(
        kind=target.kind,
        likes=target.like_count,
        views=target.view_count,
        liked=liked,
        comments_enabled=target.comments_enabled,
        count=target.comment_count,
        comments=comments,
        can_write=confirmed and target.comments_enabled,
    )
