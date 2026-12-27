"""What gains attention now. The worker recounts it every few minutes.

Attention is views, likes, comments and cooked dishes of other people, each person once a day.
The last hour weighs the most, then the last day, then the week. The sum is multiplied by the
growth (the last day against a usual day of the week before it) and by the freshness: so a new
recipe that takes off stands above an old one that is looked at as always, an old one may rise
again, and likes of long ago do nothing.
"""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.snaps.service import POST_PHOTOS, SNAP_PHOTOS

DAYS = 7
VIEW, LIKE, COMMENT, COOK = 1.0, 3.0, 4.0, 5.0
# One point of the last hour is worth so many of the last day.
HOUR_WEIGHT = 4.0
# The growth never does more than this either way.
SLOWEST, FASTEST = 0.5, 3.0
# A new thing counts twice, one of a week ago by a third more.
FRESH_DAYS = 7.0
# From how many points on it is said to be popular over the hour, the day, the week.
HOT = {"hour": 10, "day": 20, "week": 40}

# A photo of the dish counts as much as the mark itself, one a week from each person.
_PHOTOS = f"{SNAP_PHOTOS} UNION ALL {POST_PHOTOS}"
_COOKED = """
    UNION ALL
    SELECT c.recipe_id, min(c.cooked_at), {cook}
      FROM cooked c JOIN recipe t ON t.id = c.recipe_id
     WHERE c.cooked_at > now() - interval '{days} days' AND c.user_id IS DISTINCT FROM t.author_id
     GROUP BY c.recipe_id, c.user_id, c.cooked_at::date
    UNION ALL
    SELECT g.recipe_id, min(g.created_at), {cook}
      FROM ({photos}) g JOIN recipe t ON t.id = g.recipe_id
     WHERE g.created_at > now() - interval '{days} days'
       AND g.author_id IS DISTINCT FROM t.author_id
     GROUP BY g.recipe_id, g.author_id"""
_SCORE = """
WITH events AS (
    SELECT target_id AS id, hour AS at, views * {view} AS points
      FROM view_hour WHERE target_type = '{kind}' AND hour > now() - interval '{days} days'
    UNION ALL
    SELECT l.{kind}_id, l.created_at, {like}
      FROM {kind}_like l JOIN {kind} t ON t.id = l.{kind}_id
     WHERE l.created_at > now() - interval '{days} days'
       AND l.user_id IS DISTINCT FROM t.author_id
    UNION ALL
    SELECT c.{kind}_id, min(c.created_at), {comment}
      FROM comment c JOIN {kind} t ON t.id = c.{kind}_id
     WHERE NOT c.hidden AND c.created_at > now() - interval '{days} days'
       AND c.author_id IS DISTINCT FROM t.author_id
     GROUP BY c.{kind}_id, c.author_id, c.created_at::date{cooked}
), windows AS (
    SELECT e.id, t.created_at,
           -- Views are kept by the hour: this hour and the one before it.
           coalesce(sum(points) FILTER (
               WHERE at >= date_trunc('hour', now()) - interval '1 hour'), 0) AS hour,
           coalesce(sum(points) FILTER (WHERE at > now() - interval '24 hours'), 0) AS day,
           sum(points) AS week
      FROM events e JOIN {kind} t ON t.id = e.id GROUP BY e.id, t.created_at
), scores AS (
    SELECT id, hour, day, week,
           ({hour_weight} * hour + day + week / 7)
           * least({fastest}, greatest({slowest}, (day + 1) / ((week - day) / 6 + 1)))
           * (1 + exp(-extract(epoch FROM now() - created_at) / 86400 / {fresh})) AS score
      FROM windows
)
UPDATE {kind} t
   SET trend_score = coalesce(s.score, 0),
       trend_label = CASE WHEN s.hour >= {hot_hour} THEN 'hour' WHEN s.day >= {hot_day} THEN 'day'
                          WHEN s.week >= {hot_week} THEN 'week' END
  FROM {kind} x LEFT JOIN scores s ON s.id = x.id
 WHERE t.id = x.id AND (s.id IS NOT NULL OR x.trend_score <> 0)
"""


async def recount(db: AsyncSession) -> None:
    for kind in ("recipe", "post"):
        cooked = _COOKED.format(cook=COOK, days=DAYS, photos=_PHOTOS) if kind == "recipe" else ""
        await db.execute(
            text(
                _SCORE.format(
                    kind=kind,
                    days=DAYS,
                    view=VIEW,
                    like=LIKE,
                    comment=COMMENT,
                    cooked=cooked,
                    hour_weight=HOUR_WEIGHT,
                    slowest=SLOWEST,
                    fastest=FASTEST,
                    fresh=FRESH_DAYS,
                    hot_hour=HOT["hour"],
                    hot_day=HOT["day"],
                    hot_week=HOT["week"],
                )
            )
        )
    # Hours older than the window are of no use any more.
    await db.execute(
        text("DELETE FROM view_hour WHERE hour < now() - make_interval(days => :days)"),
        {"days": DAYS},
    )
    await db.commit()
