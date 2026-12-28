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
from davai_pokuffaem.match import service as match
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

# One page of a tab where only the order matters: the first rows of each kind are enough, so
# the database need not put everything in order. `after` is the place where the last page ended.
_FIRST = """
SELECT o.kind, o.id, o.author_id, 0 AS seen, o.key FROM (
    (SELECT 'post' AS kind, p.id, p.author_id, {post_key} AS key
       FROM post p JOIN "user" u ON u.id = p.author_id
      WHERE NOT p.hidden AND NOT u.hidden AND {post_authors} {post_after}
      ORDER BY {post_order} DESC, p.id DESC LIMIT :limit)
    UNION ALL
    (SELECT 'recipe', r.id, r.author_id, {recipe_key}
       FROM recipe r JOIN recipe_revision v ON v.id = r.published_revision_id
       JOIN "user" u ON u.id = r.author_id
      WHERE NOT r.hidden AND r.slug IS NOT NULL AND NOT u.hidden AND {recipe_authors}
            {recipe_after}
      ORDER BY {recipe_order} DESC, r.id DESC LIMIT :limit)
) o ORDER BY o.key DESC, o.kind, o.id DESC LIMIT :limit"""
_EPOCH = "round(extract(epoch FROM {})::numeric, 6)"
_TREND = "round({}.trend_score::numeric, 6)"
# Back from the key of a cursor to the moment, to the microsecond.
_MOMENT = (
    "('epoch'::timestamptz + (CAST(:c_key AS numeric) * 1000000)::bigint"
    " * interval '1 microsecond')"
)
_PUBLISHED = "coalesce(v.submitted_at, r.created_at)"


def _after(kind: str, order: str, place: str) -> str:
    """Rows of a kind that go after the cursor: by the order, then by the kind, then by the id."""
    alias = "p" if kind == "post" else "r"
    return (
        f"AND {order} <= {place} AND ({order} < {place} OR '{kind}' > CAST(:c_kind AS text)"
        f" OR ('{kind}' = CAST(:c_kind AS text) AND {alias}.id < CAST(:c_id AS int)))"
    )


def _first(tab: str, *, along: bool) -> str:
    """The query of a page of "all" or "popular"; `along` when it goes on from a cursor."""
    if tab == "popular":
        post_order, recipe_order, place = (
            _TREND.format("p"),
            _TREND.format("r"),
            "CAST(:c_key AS numeric)",
        )
        keys, seen_by = (post_order, recipe_order), (_POPULAR_POSTS, _POPULAR_RECIPES)
    else:
        post_order, recipe_order, place = "p.created_at", _PUBLISHED, _MOMENT
        keys = (_EPOCH.format(post_order), _EPOCH.format(recipe_order))
        seen_by = (_ALL_POSTS, _ALL_RECIPES)
    return _FIRST.format(
        post_key=keys[0],
        recipe_key=keys[1],
        post_authors=seen_by[0],
        recipe_authors=seen_by[1],
        post_order=post_order,
        recipe_order=recipe_order,
        post_after=_after("post", post_order, place) if along else "",
        recipe_after=_after("recipe", recipe_order, place) if along else "",
    )


_KEYS = {
    "new": "extract(epoch FROM i.at)",
    "popular": "i.views",
    "liked": "i.likes",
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
        feed = await _ordered(db, storage, avatars, cache, viewer, tab, sort, cursor)
    feed.follows = following
    # The first tab does not show them.
    if not following and not cursor and tab != "all":
        feed.suggestions = await suggestions(db, avatars, cache, viewer_id)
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
    # Everyone has a list of their own that is made anew once in a while; that of guests is one.
    every = taste.GUESTS_SECONDS if viewer is None else taste.MEMBERS_SECONDS
    if every and not along:
        # The moments differ, so that the lists of all people are not made at the same time.
        started -= (started + (viewer.id * 37 if viewer else 0)) % every
    picks, cold = await taste.listed(
        db,
        cache,
        viewer.id if viewer else 0,
        started,
        again=along is not None or every > 0,
    )
    shown = picks[offset : offset + PAGE]
    items = await _filled(db, storage, avatars, cache, [(p.kind, p.id) for p in shown], viewer)
    feed = Feed(items, "for_you", "", follows=False, cold=cold)
    if offset + PAGE < len(picks):
        feed.next_cursor = f"fy_{started}_{offset + PAGE}"
    return feed


async def _ordered(
    db: AsyncSession,
    storage: Storage,
    avatars: Storage,
    cache: Redis,
    viewer: User | None,
    tab: str,
    sort: str,
    cursor: str,
) -> Feed:
    """The tabs that go by one number: the time, the trend, the views or the likes."""
    viewer_id = viewer.id if viewer else 0
    if tab != "follows":
        return await _by_order(db, storage, avatars, cache, viewer, tab, cursor)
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
           (s.seen_at IS NOT NULL AND s.seen_at < to_timestamp(:started))::int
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
    return await _cut(db, storage, avatars, cache, viewer, tab, sort, started, rows)


async def _by_order(
    db: AsyncSession,
    storage: Storage,
    avatars: Storage,
    cache: Redis,
    viewer: User | None,
    tab: str,
    cursor: str,
) -> Feed:
    """A page of "all" or "popular"."""
    after = parse(cursor)
    params: dict[str, object] = {"viewer": viewer.id if viewer else 0, "limit": PAGE + 1}
    if after is not None:
        params |= {"c_key": after.key, "c_kind": after.kind, "c_id": after.id}
    found = await db.execute(text(_first(tab, along=after is not None)), params)
    rows: list[tuple[Any, ...]] = [tuple(row) for row in found.all()]
    sort = "trend" if tab == "popular" else "new"
    return await _cut(db, storage, avatars, cache, viewer, tab, sort, 0, rows)


async def _cut(
    db: AsyncSession,
    storage: Storage,
    avatars: Storage,
    cache: Redis,
    viewer: User | None,
    tab: str,
    sort: str,
    started: int,
    rows: list[tuple[Any, ...]],
) -> Feed:
    """The page itself: one row more than fits says that there is a next one."""
    more = len(rows) > PAGE
    rows = rows[:PAGE]
    feed = Feed(await _filled(db, storage, avatars, cache, rows, viewer), tab, sort, follows=False)
    if more and rows:
        kind, id_, _, seen, key_value = rows[-1]
        feed.next_cursor = str(Cursor(started, seen, key_value, kind, id_))
    return feed


async def _filled(
    db: AsyncSession,
    storage: Storage,
    avatars: Storage,
    cache: Redis,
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
        await match.mark(db, cache, viewer_id, result.cards)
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


async def suggestions(
    db: AsyncSession, avatars: Storage, cache: Redis, viewer_id: int
) -> list[people.Face]:
    """Authors most followed, except oneself and those one already follows or asked."""
    followers = (
        select(func.count())
        .where(Follow.followee_id == User.id, Follow.status == ACTIVE)
        .scalar_subquery()
    )
    ranked = select(User.id).where(User.hidden.is_(False)).order_by(followers.desc(), User.id)
    return await people.first_of(
        db, avatars, cache, "people:followed", ranked, viewer_id or None, SUGGESTED
    )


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
