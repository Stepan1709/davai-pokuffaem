"""The feed and its tabs.

"all": everything one may see, strictly the newest first. "for_you": see feed.taste.
"popular": what gains attention now, see popularity.trend. "follows": the posts and recipes of
the people one follows; what one has already seen goes after what is new there, and "already"
means before this scrolling started, so that the order stays put while one scrolls. Pages are
cut by a cursor.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

from redis.asyncio import Redis
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.catalog import search
from davai_pokuffaem.core.storage import Storage
from davai_pokuffaem.feed import taste
from davai_pokuffaem.feed.models import FeedSeen
from davai_pokuffaem.people import follows
from davai_pokuffaem.people import service as people
from davai_pokuffaem.people.models import ACTIVE, Follow
from davai_pokuffaem.posts import service as posts
from davai_pokuffaem.posts.models import Post
from davai_pokuffaem.talk.models import RecipeLike

PAGE = 20
SEEN_DAYS = 14
TABS = ("all", "for_you", "popular", "follows")
# Of the tab of follows.
SORTS = ("new", "popular", "liked")
SUGGESTED = 6
KINDS = ("post", "recipe")
_ALONG = re.compile(r"^fy_(\d{1,12})_(\d{1,4})$")
_CURSOR = re.compile(r"^(\d{1,12})_([01])_(\d{1,20}(?:\.\d{1,6})?)_(post|recipe)_(\d{1,12})$")


@dataclass
class Item:
    kind: str
    id: int
    post: posts.Shown | None = None
    recipe: search.Card | None = None
    author: people.Face | None = None
    # For a recipe: the reader's own like and when it was published (a post carries its own).
    liked: bool = False
    at: datetime | None = None


@dataclass
class Feed:
    items: list[Item]
    tab: str
    sort: str
    # Whether one follows anyone at all.
    follows: bool
    # Nothing is known of the taste yet: "for you" goes by what is popular and fresh.
    cold: bool = False
    next_cursor: str = ""
    suggestions: list[people.Face] = field(default_factory=list)


@dataclass(frozen=True)
class Cursor:
    started: int
    seen: int
    # Exact, as the database rounds it: a float would drift and repeat or skip a row.
    key: Decimal
    kind: str
    id: int

    def __str__(self) -> str:
        return f"{self.started}_{self.seen}_{self.key}_{self.kind}_{self.id}"


def parse(cursor: str) -> Cursor | None:
    found = _CURSOR.fullmatch(cursor)
    if found is None:
        return None
    started, seen, key, kind, id_ = found.groups()
    return Cursor(int(started), int(seen), Decimal(key), kind, int(id_))


# The posts and recipes one may see in the feed, with what they are ordered by.
_ITEMS = """
SELECT 'post' AS kind, p.id, p.author_id, p.created_at AS at, p.view_count AS views,
       p.like_count AS likes, p.trend_score AS trend
  FROM post p JOIN "user" u ON u.id = p.author_id
 WHERE NOT p.hidden AND NOT u.hidden AND {post_authors}
UNION ALL
SELECT 'recipe', r.id, r.author_id, coalesce(v.submitted_at, r.created_at), r.view_count,
       r.like_count, r.trend_score
  FROM recipe r JOIN recipe_revision v ON v.id = r.published_revision_id
  JOIN "user" u ON u.id = r.author_id
 WHERE NOT r.hidden AND r.slug IS NOT NULL AND NOT u.hidden AND {recipe_authors}
"""

_FOLLOWED = (
    "{alias}.author_id IN (SELECT followee_id FROM follow"
    " WHERE follower_id = :viewer AND status = 'active')"
)
# Everything one may see: open profiles, those one follows, and one's own.
_ALL_POSTS = "(NOT u.closed OR p.author_id = :viewer OR " + _FOLLOWED.format(alias="p") + ")"
_ALL_RECIPES = (
    "(r.visibility = 'public' OR (r.visibility = 'followers' AND (r.author_id = :viewer OR "
    + _FOLLOWED.format(alias="r")
    + ")))"
)
# Popular now: open profiles only, and recipes shown to everyone.
_POPULAR_POSTS = "NOT u.closed AND p.trend_score > 0 AND p.author_id <> :viewer"
_POPULAR_RECIPES = "r.visibility = 'public' AND r.trend_score > 0 AND r.author_id <> :viewer"

_KEYS = {
    "new": "extract(epoch FROM i.at)",
    "popular": "i.views",
    "liked": "i.likes",
    "trend": "i.trend",
}


async def follows_anyone(db: AsyncSession, user_id: int) -> bool:
    return await follows.follows_anyone(db, user_id)


async def page(
    db: AsyncSession,
    storage: Storage,
    avatars: Storage,
    cache: Redis,
    viewer: User | None,
    tab: str = "all",
    sort: str = "new",
    cursor: str = "",
) -> Feed:
    tab = tab if tab in TABS else "all"
    viewer_id = viewer.id if viewer else 0
    following = viewer is not None and await follows_anyone(db, viewer_id)
    if tab == "for_you":
        feed = await _for_you(db, storage, avatars, cache, viewer, cursor)
    else:
        feed = await _ordered(db, storage, avatars, viewer, tab, sort, cursor)
    feed.follows = following
    if not following and not cursor:
        feed.suggestions = await suggestions(db, avatars, viewer_id)
    return feed


async def _for_you(
    db: AsyncSession,
    storage: Storage,
    avatars: Storage,
    cache: Redis,
    viewer: User | None,
    cursor: str,
) -> Feed:
    along = _ALONG.fullmatch(cursor)
    now = int(await db.scalar(text("SELECT extract(epoch FROM now())")) or 0)
    started, offset = (int(along[1]), int(along[2])) if along else (now, 0)
    if viewer is None and not along:
        started -= started % taste.GUESTS_SECONDS
    picks, cold = await taste.listed(
        db,
        cache,
        viewer.id if viewer else 0,
        started,
        again=along is not None or viewer is None,
    )
    shown = picks[offset : offset + PAGE]
    items = await _filled(db, storage, avatars, [(p.kind, p.id) for p in shown], viewer)
    feed = Feed(items, "for_you", "", follows=False, cold=cold)
    if offset + PAGE < len(picks):
        feed.next_cursor = f"fy_{started}_{offset + PAGE}"
    return feed


async def _ordered(
    db: AsyncSession,
    storage: Storage,
    avatars: Storage,
    viewer: User | None,
    tab: str,
    sort: str,
    cursor: str,
) -> Feed:
    """The tabs that go by one number: the time, the trend, the views or the likes."""
    viewer_id = viewer.id if viewer else 0
    # Only among those one follows does the seen go below: the others are what they say.
    lowers_seen = tab == "follows"
    if tab == "popular":
        sort = "trend"
        items_sql = _ITEMS.format(post_authors=_POPULAR_POSTS, recipe_authors=_POPULAR_RECIPES)
    elif tab == "all":
        sort = "new"
        items_sql = _ITEMS.format(post_authors=_ALL_POSTS, recipe_authors=_ALL_RECIPES)
    else:
        sort = sort if sort in SORTS else "new"
        items_sql = _ITEMS.format(
            post_authors=_FOLLOWED.format(alias="p"),
            # A followed author's recipes for followers are for us too.
            recipe_authors=_FOLLOWED.format(alias="r") + " AND r.visibility <> 'hidden'",
        )
    after = parse(cursor)
    # The clock of the database: "seen before" is compared with its own times.
    now = await db.scalar(text("SELECT extract(epoch FROM now())"))
    started = after.started if after else int(now or 0)
    key = _KEYS[sort]
    # Ordered by: not seen first, then the key from the biggest, then the newest.
    ordered = f"""
SELECT * FROM (
    SELECT i.kind, i.id, i.author_id,
           (:lowers AND s.seen_at IS NOT NULL AND s.seen_at < to_timestamp(:started))::int
             AS seen,
           round(({key})::numeric, 6) AS key
      FROM ({items_sql}) i
      LEFT JOIN feed_seen s
        ON s.user_id = :viewer AND s.target_type = i.kind AND s.target_id = i.id
) o
"""  # noqa: S608 (fixed pieces)
    where = ""
    params: dict[str, object] = {
        "viewer": viewer_id,
        "started": started,
        "lowers": lowers_seen,
        "limit": PAGE + 1,
    }
    if after is not None:
        where = (
            " WHERE (o.seen, -o.key, o.kind, -o.id) > (CAST(:c_seen AS int),"
            " -CAST(:c_key AS numeric), CAST(:c_kind AS text), -CAST(:c_id AS int))"
        )
        params |= {"c_seen": after.seen, "c_key": after.key, "c_kind": after.kind, "c_id": after.id}
    rows: list[tuple[Any, ...]] = [
        tuple(row)
        for row in (
            await db.execute(
                text(
                    ordered + where + " ORDER BY o.seen, o.key DESC, o.kind, o.id DESC LIMIT :limit"
                ),
                params,
            )
        ).all()
    ]
    more = len(rows) > PAGE
    rows = rows[:PAGE]
    feed = Feed(await _filled(db, storage, avatars, rows, viewer), tab, sort, follows=False)
    if more and rows:
        kind, id_, _, seen, key_value = rows[-1]
        feed.next_cursor = str(Cursor(started, seen, key_value, kind, id_))
    return feed


async def _filled(
    db: AsyncSession,
    storage: Storage,
    avatars: Storage,
    rows: list[tuple[Any, ...]],
    viewer: User | None,
) -> list[Item]:
    viewer_id = viewer.id if viewer else None
    # The list may have been made a while ago: what was hidden since is left out.
    listed = [row[1] for row in rows if row[0] == "post"]
    post_ids = await visible_posts(db, viewer_id, listed, own=True) if listed else []
    recipe_ids = [row[1] for row in rows if row[0] == "recipe"]
    shown: dict[int, posts.Shown] = {}
    if post_ids:
        found = (
            await db.execute(
                select(Post, User)
                .join(User, User.id == Post.author_id)
                .where(Post.id.in_(post_ids))
            )
        ).all()
        pairs = [(post, author) for post, author in found]
        shown = {s.id: s for s in await posts.shown(db, storage, avatars, pairs, viewer_id)}
    cards: dict[int, search.Card] = {}
    authors: dict[int, people.Face] = {}
    published: dict[int, datetime] = {}
    if recipe_ids:
        result = await search.run(
            db, search.Query(recipe_ids=tuple(recipe_ids), show_all=True), viewer_id
        )
        by_slug = {card.slug: card for card in result.cards}
        for recipe_id, slug, author, at in (
            await db.execute(
                text(
                    "SELECT r.id, r.slug, u.id AS author, coalesce(v.submitted_at, r.created_at)"
                    ' FROM recipe r JOIN "user" u ON u.id = r.author_id'
                    " LEFT JOIN recipe_revision v ON v.id = r.published_revision_id"
                    " WHERE r.id = ANY(:ids)"
                ),
                {"ids": recipe_ids},
            )
        ).all():
            if slug in by_slug:
                cards[recipe_id] = by_slug[slug]
                published[recipe_id] = at
            user = await db.get(User, author)
            if user is not None:
                authors[recipe_id] = people.face(user, avatars)
    liked_recipes: set[int] = set()
    if viewer_id is not None and recipe_ids:
        liked_recipes = set(
            await db.scalars(
                select(RecipeLike.recipe_id).where(
                    RecipeLike.user_id == viewer_id, RecipeLike.recipe_id.in_(recipe_ids)
                )
            )
        )
    items = []
    for kind, id_, *_ in rows:
        if kind == "post" and id_ in shown:
            items.append(Item(kind, id_, post=shown[id_]))
        elif kind == "recipe" and id_ in cards:
            item = Item(kind, id_, recipe=cards[id_], author=authors.get(id_))
            item.liked = id_ in liked_recipes
            item.at = published.get(id_)
            items.append(item)
    return items


async def suggestions(db: AsyncSession, avatars: Storage, viewer_id: int) -> list[people.Face]:
    """Authors most followed, except oneself and those one already follows or asked."""
    asked = select(Follow.followee_id).where(Follow.follower_id == viewer_id)
    followers = (
        select(func.count())
        .where(Follow.followee_id == User.id, Follow.status == ACTIVE)
        .scalar_subquery()
    )
    found = await db.scalars(
        select(User)
        .where(User.id != viewer_id, User.id.not_in(asked), User.hidden.is_(False))
        .order_by(followers.desc(), User.id)
        .limit(SUGGESTED)
    )
    return [people.face(user, avatars) for user in found]


async def visible_posts(
    db: AsyncSession, viewer_id: int | None, ids: list[int], *, own: bool
) -> list[int]:
    """Of these posts, those that this viewer may see now; their own ones only when asked for."""
    rows = await db.scalars(
        text(
            'SELECT p.id FROM post p JOIN "user" u ON u.id = p.author_id'  # noqa: S608 (constants)
            f" WHERE p.id = ANY(:ids) AND NOT p.hidden AND NOT u.hidden AND {_ALL_POSTS}"
            " AND (:own OR p.author_id <> :viewer)"
        ),
        {"ids": ids, "viewer": viewer_id or 0, "own": own},
    )
    return list(rows)


async def mark_seen(db: AsyncSession, user_id: int, items: list[tuple[str, int]]) -> None:
    """What was shown on screen; the first time stays."""
    rows = [
        {"user_id": user_id, "target_type": kind, "target_id": id_}
        for kind, id_ in items
        if kind in KINDS
    ]
    if rows:
        await db.execute(insert(FeedSeen).values(rows).on_conflict_do_nothing())
        await db.commit()


async def forget_old(db: AsyncSession) -> None:
    await db.execute(
        text("DELETE FROM feed_seen WHERE seen_at < now() - make_interval(days => :days)"),
        {"days": SEEN_DAYS},
    )
    await db.commit()
