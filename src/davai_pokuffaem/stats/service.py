"""An author's numbers for a week, a month or a year, by days or by months."""

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.core.clock import ZONE
from davai_pokuffaem.popularity import views

PERIODS = {"week": 7, "month": 30, "year": 365}
METRICS = ("followers", "views", "likes", "comments")
_ZONE = views.ZONE_INTERVAL

_SERIES = """
WITH events AS (
    SELECT created_at AS at, 'followers' AS metric, 1 AS n FROM follow
     WHERE followee_id = :user AND status = 'active'
    UNION ALL
    SELECT l.created_at, 'likes', 1 FROM recipe_like l JOIN recipe r ON r.id = l.recipe_id
     WHERE r.author_id = :user AND l.user_id <> :user
    UNION ALL
    SELECT l.created_at, 'likes', 1 FROM post_like l JOIN post p ON p.id = l.post_id
     WHERE p.author_id = :user AND l.user_id <> :user
    UNION ALL
    SELECT l.created_at, 'likes', 1 FROM comment_like l JOIN comment c ON c.id = l.comment_id
     WHERE c.author_id = :user AND l.user_id <> :user
    UNION ALL
    SELECT c.created_at, 'comments', 1 FROM comment c
      LEFT JOIN recipe r ON r.id = c.recipe_id LEFT JOIN post p ON p.id = c.post_id
     WHERE coalesce(r.author_id, p.author_id) = :user AND c.author_id <> :user AND NOT c.hidden
)
SELECT (at AT TIME ZONE CAST(:zone AS interval))::date AS day, metric, sum(n)::int AS n FROM events
 WHERE (at AT TIME ZONE CAST(:zone AS interval))::date >= :since
 GROUP BY 1, 2
UNION ALL
SELECT day, 'views', views FROM author_day WHERE user_id = :user AND day >= :since
"""


@dataclass
class Bucket:
    """A day, or a month in the year's view."""

    label: str
    followers: int = 0
    views: int = 0
    likes: int = 0
    comments: int = 0


@dataclass
class Stats:
    period: str
    totals: Bucket
    buckets: list[Bucket] = field(default_factory=list)


MONTHS = ("янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек")


def today() -> date:
    return datetime.now(ZONE).date()


async def of(db: AsyncSession, user_id: int, period: str, now: date | None = None) -> Stats:
    period = period if period in PERIODS else "week"
    last = now or today()
    since = last - timedelta(days=PERIODS[period] - 1)
    rows = await db.execute(text(_SERIES), {"user": user_id, "zone": _ZONE, "since": since})
    by_year = period == "year"
    buckets: dict[str, Bucket] = {}
    if by_year:
        month = date(since.year, since.month, 1)
        while month <= last:
            key = month.strftime("%Y-%m")
            buckets[key] = Bucket(f"{MONTHS[month.month - 1]} {month.year}")
            month = date(month.year + (month.month == 12), month.month % 12 + 1, 1)
    else:
        day = since
        while day <= last:
            buckets[day.isoformat()] = Bucket(day.strftime("%d.%m"))
            day += timedelta(days=1)
    totals = Bucket("всего")
    for day, metric, n in rows:
        key = day.strftime("%Y-%m") if by_year else day.isoformat()
        if key in buckets and metric in METRICS:
            setattr(buckets[key], metric, getattr(buckets[key], metric) + n)
            setattr(totals, metric, getattr(totals, metric) + n)
    return Stats(period, totals, list(buckets.values()))
