"""What a year in the kitchen comes to.

It opens on the 20th of December, is offered until the end of January and stays afterwards. The
owner sees everything of their own; by a link others see only what they could open themselves.
"""

import secrets
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.awards import service as awards
from davai_pokuffaem.awards.models import Award
from davai_pokuffaem.catalog import search
from davai_pokuffaem.core.clock import ZONE
from davai_pokuffaem.core.storage import Storage
from davai_pokuffaem.goals import service as goals
from davai_pokuffaem.people import visibility
from davai_pokuffaem.recipes import cooked, photos
from davai_pokuffaem.recipes.models import Cuisine, Recipe, RecipeRevision
from davai_pokuffaem.snaps.service import POST_PHOTOS, SNAP_PHOTOS
from davai_pokuffaem.streaks.weeks import WEEK, monday
from davai_pokuffaem.year.models import YearShare

OPENS = (12, 20)
SEASON_ENDS = (1, 31)
# With fewer dishes the story is short and offers something to cook.
FULL_FROM = 5
IDEAS = 3
CUISINES = 3
# One time says nothing of a favourite.
FAVOURITE_FROM = 2
SNIPPET = 140
PHOTOS = 6


def now() -> datetime:
    return datetime.now(ZONE)


# --- when


@dataclass(frozen=True)
class Offer:
    """The year offered on the pages now, and the last one there is."""

    season: int | None
    latest: int | None


def years(user: User) -> list[int]:
    """The years this person can look back at, the last first."""
    today = now().astimezone(ZONE).date()
    last = today.year if (today.month, today.day) >= OPENS else today.year - 1
    return list(range(last, user.created_at.astimezone(ZONE).year - 1, -1))


def offer(user: User) -> Offer:
    today = now().astimezone(ZONE).date()
    there = years(user)
    if not there:
        return Offer(None, None)
    on = (today.month, today.day) >= OPENS or (today.month, today.day) <= SEASON_ENDS
    return Offer(there[0] if on else None, there[0])


# --- what


@dataclass
class Often:
    title: str
    slug: str
    times: int


@dataclass
class Taste:
    code: str
    name: str
    times: int


@dataclass
class Month:
    number: int
    dishes: int


@dataclass
class Post:
    id: int
    text: str
    likes: int


@dataclass
class Won:
    id: int
    title: str
    badge: str


@dataclass
class Author:
    """What came of one's own recipes."""

    recipes: int
    # How many times other people cooked them.
    cooked: int
    followers: int
    views: int
    best: Often | None


@dataclass
class Photo:
    """A dish of one's own, by whoever's recipe."""

    photo: str
    title: str
    slug: str


@dataclass
class Summary:
    full: bool
    dishes: int = 0
    different: int = 0
    # At the stove, by the active time of the recipes.
    minutes: int = 0
    cuisines: list[Taste] = field(default_factory=list)
    favourite: Often | None = None
    # The one with the most dishes.
    month: Month | None = None
    # The most weeks in a row with cooking.
    weeks: int = 0
    post: Post | None = None
    challenges: list[Won] = field(default_factory=list)
    awards: list[awards.Earned] = field(default_factory=list)
    author: Author | None = None
    photos: list[Photo] = field(default_factory=list)
    goal: goals.Shown | None = None


async def _shown(db: AsyncSession, recipe: Recipe, viewer_id: int | None) -> bool:
    return not recipe.hidden and await visibility.can_see(
        db, recipe.visibility, recipe.author_id, viewer_id
    )


async def _cooking(
    db: AsyncSession, summary: Summary, person: User, viewer_id: int | None, year: int
) -> None:
    times = {
        recipe_id: kept
        for recipe_id, moments in (await cooked.moments(db, person.id)).items()
        if (kept := [at for at in moments if at.astimezone(ZONE).year == year])
    }
    every = [at.astimezone(ZONE) for moments in times.values() for at in moments]
    if not every:
        return
    summary.dishes, summary.different = len(every), len(times)
    months = Counter(at.month for at in every)
    best_month = max(months, key=lambda number: (months[number], number))
    summary.month = Month(best_month, months[best_month])
    summary.weeks = _in_a_row({monday(at) for at in every})

    rows = (
        await db.execute(
            select(Recipe, RecipeRevision.title, RecipeRevision.active_minutes, Cuisine)
            .join(RecipeRevision, RecipeRevision.id == Recipe.published_revision_id)
            .outerjoin(Cuisine, Cuisine.id == RecipeRevision.cuisine_id)
            .where(Recipe.id.in_(times))
        )
    ).all()
    tastes: dict[str, Taste] = {}
    for recipe, _, minutes, cuisine in rows:
        often = len(times[recipe.id])
        summary.minutes += (minutes or 0) * often
        if cuisine is not None and cuisine.code != "other":
            taste = tastes.setdefault(cuisine.code, Taste(cuisine.code, cuisine.name, 0))
            taste.times += often
    summary.cuisines = sorted(tastes.values(), key=lambda t: (-t.times, t.name))[:CUISINES]
    # Of equals the one cooked last.
    for recipe, title, _, _ in sorted(
        rows, key=lambda row: (len(times[row[0].id]), times[row[0].id][-1]), reverse=True
    ):
        if len(times[recipe.id]) < FAVOURITE_FROM:
            break
        if await _shown(db, recipe, viewer_id):
            summary.favourite = Often(title, recipe.slug or "", len(times[recipe.id]))
            break


def _in_a_row(weeks: set[date]) -> int:
    best = length = 0
    before: date | None = None
    for week in sorted(weeks):
        length = length + 1 if before is not None and week - before == WEEK else 1
        best, before = max(best, length), week
    return best


_POST = text("""
SELECT p.id, p.text, count(*) AS likes
  FROM post p JOIN post_like l ON l.post_id = p.id AND l.user_id <> p.author_id
 WHERE p.author_id = :person AND NOT p.hidden AND p.created_at >= :since AND p.created_at < :till
   AND EXISTS (SELECT 1 FROM post_recipe pr WHERE pr.post_id = p.id)
 GROUP BY p.id ORDER BY likes DESC, p.id DESC LIMIT 1""")

_WON = text("""
SELECT c.id, c.title, c.badge FROM challenge_result x JOIN challenge c ON c.id = x.challenge_id
 WHERE x.user_id = :person AND x.done AND c.settled_at IS NOT NULL
   AND c.ends >= :first AND c.ends < :next ORDER BY c.ends, c.id""")

_AUTHOR = text("""
WITH mine AS (
    SELECT r.id, (SELECT min(v.submitted_at) FROM recipe_revision v WHERE v.recipe_id = r.id)
           AS submitted_at, r.created_at
      FROM recipe r
     WHERE r.author_id = :person AND r.published_revision_id IS NOT NULL AND NOT r.hidden
)
SELECT count(*) FILTER (WHERE at < :till) AS there,
       count(*) FILTER (WHERE at >= :since AND at < :till) AS recipes,
       (SELECT count(*) FROM follow WHERE followee_id = :person AND status = 'active'
           AND created_at >= :since AND created_at < :till) AS followers,
       (SELECT coalesce(sum(views), 0) FROM author_day WHERE user_id = :person
           AND day >= :first AND day < :next) AS views
  FROM (SELECT coalesce(submitted_at, created_at) AS at FROM mine) m""")

# A mark and a post of the same day tell of the same dish.
_BY_OTHERS = text("""
SELECT recipe_id, count(*) AS times FROM (
    SELECT e.user_id, e.recipe_id, (e.at AT TIME ZONE 'Europe/Moscow')::date
      FROM (SELECT user_id, recipe_id, cooked_at AS at FROM cooked
            UNION ALL
            SELECT p.author_id, pr.recipe_id, p.created_at
              FROM post p JOIN post_recipe pr ON pr.post_id = p.id WHERE NOT p.hidden) e
      JOIN recipe r ON r.id = e.recipe_id
     WHERE r.author_id = :person AND e.user_id <> :person AND NOT r.hidden
       AND e.at >= :since AND e.at < :till
     GROUP BY 1, 2, 3) d
 GROUP BY recipe_id ORDER BY times DESC, recipe_id DESC""")


async def _author(
    db: AsyncSession, person: User, viewer_id: int | None, period: dict[str, object]
) -> Author | None:
    row = (await db.execute(_AUTHOR, {"person": person.id, **period})).one()
    if not row.there:
        return None
    others = (
        await db.execute(
            _BY_OTHERS, {"person": person.id, "since": period["since"], "till": period["till"]}
        )
    ).all()
    author = Author(row.recipes, sum(r.times for r in others), row.followers, row.views, None)
    for recipe_id, often in others:
        recipe = await db.get_one(Recipe, recipe_id)
        if await _shown(db, recipe, viewer_id):
            title = await db.scalar(
                select(RecipeRevision.title).where(
                    RecipeRevision.id == recipe.published_revision_id
                )
            )
            author.best = Often(title or "", recipe.slug or "", often)
            break
    return author


_PHOTOS = text(
    f"SELECT g.key, g.recipe_id FROM ({SNAP_PHOTOS} UNION ALL {POST_PHOTOS}) g"  # noqa: S608
    " WHERE g.author_id = :person AND g.created_at >= :since AND g.created_at < :till"
    " ORDER BY g.like_count DESC, g.created_at DESC LIMIT 30"
)


async def _photos(
    db: AsyncSession, storage: Storage, viewer_id: int | None, moments: dict[str, object]
) -> list[Photo]:
    """The most liked ones, of recipes that the viewer may open."""
    found: list[Photo] = []
    for key, recipe_id in (await db.execute(_PHOTOS, moments)).all():
        recipe = await db.get_one(Recipe, recipe_id)
        if len(found) < PHOTOS and await _shown(db, recipe, viewer_id):
            title = await db.scalar(
                select(RecipeRevision.title).where(
                    RecipeRevision.id == recipe.published_revision_id
                )
            )
            found.append(Photo(photos.url(storage, key, "s"), title or "", recipe.slug or ""))
    return found


async def summary(
    db: AsyncSession, storage: Storage, person: User, year: int, *, own: bool
) -> Summary:
    """For the owner, or for anyone who has the link."""
    viewer_id = person.id if own else None
    first, following = date(year, 1, 1), date(year + 1, 1, 1)
    since = datetime(year, 1, 1, tzinfo=ZONE)
    till = datetime(year + 1, 1, 1, tzinfo=ZONE)
    moments: dict[str, object] = {"person": person.id, "since": since, "till": till}

    found = Summary(full=False)
    await _cooking(db, found, person, viewer_id, year)
    found.full = found.dishes >= FULL_FROM
    # By a link to a closed profile the goal is not told, as on the profile itself.
    if own or not person.closed:
        found.goal = await goals.of_year(db, person.id, year, own=own)
    # Posts and photos of a closed profile are for its followers.
    if own or not person.closed:
        found.photos = await _photos(db, storage, viewer_id, moments)
        row = (await db.execute(_POST, moments)).first()
        if row is not None:
            words = " ".join(row.text.split())
            found.post = Post(
                row.id, words if len(words) <= SNIPPET else words[:SNIPPET] + "…", row.likes
            )
    days = {"person": person.id, "first": first, "next": following}
    found.challenges = [Won(*row) for row in await db.execute(_WON, days)]
    reached = set(
        await db.scalars(
            select(Award.code).where(
                Award.user_id == person.id, Award.reached_at >= since, Award.reached_at < till
            )
        )
    )
    found.awards = [a for a in await awards.earned(db, person.id) if a.code in reached]
    found.author = await _author(
        db, person, viewer_id, {"since": since, "till": till, "first": first, "next": following}
    )
    return found


async def ideas(db: AsyncSession, person: User) -> list[search.Card]:
    """Popular recipes that suit the person and that they have not cooked."""
    known = await cooked.moments(db, person.id)
    slugs = set(await db.scalars(select(Recipe.slug).where(Recipe.id.in_(known))))
    found = await search.run(db, search.Query(sort="popular"), person.id)
    return [c for c in found.cards if c.slug not in slugs and not c.problems][:IDEAS]


# --- the link


async def shared(db: AsyncSession, user_id: int, year: int) -> str | None:
    row = await db.get(YearShare, (user_id, year))
    return row.token if row else None


async def share(db: AsyncSession, user_id: int, year: int) -> str:
    await db.execute(
        insert(YearShare)
        .values(user_id=user_id, year=year, token=secrets.token_urlsafe(16))
        .on_conflict_do_nothing(index_elements=["user_id", "year"])
    )
    token = await shared(db, user_id, year)
    assert token is not None  # noqa: S101 - just inserted or already there
    return token


async def unshare(db: AsyncSession, user_id: int, year: int) -> None:
    await db.execute(delete(YearShare).where(YearShare.user_id == user_id, YearShare.year == year))


async def by_token(db: AsyncSession, token: str) -> tuple[User, int] | None:
    row = (
        await db.execute(
            select(User, YearShare.year)
            .join(YearShare, YearShare.user_id == User.id)
            .where(YearShare.token == token, User.hidden.is_(False))
        )
    ).first()
    return (row[0], row[1]) if row else None


async def exported(db: AsyncSession, user_id: int) -> list[dict[str, object]]:
    rows = await db.scalars(
        select(YearShare).where(YearShare.user_id == user_id).order_by(YearShare.year)
    )
    return [{"year": row.year, "link": f"/year/{row.token}"} for row in rows]
