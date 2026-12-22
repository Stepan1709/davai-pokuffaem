"""How quickly a recipe or a post gains attention: views, likes and comments of the last
hours, the older the less they weigh. The worker recounts it now and then."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

HOURS = 48
# Every event loses half its weight in this many hours.
HALF_LIFE_HOURS = 12
VIEW, LIKE, COMMENT = 1.0, 3.0, 4.0

_SCORE = """
WITH events AS (
    SELECT target_id AS id, hour AS at, views * {view} AS weight
      FROM view_hour WHERE target_type = '{kind}' AND hour > now() - interval '{hours} hours'
    UNION ALL
    SELECT {kind}_id, created_at, {like} FROM {kind}_like
     WHERE created_at > now() - interval '{hours} hours'
    UNION ALL
    SELECT {kind}_id, created_at, {comment} FROM comment
     WHERE {kind}_id IS NOT NULL AND NOT hidden AND created_at > now() - interval '{hours} hours'
), scores AS (
    SELECT id, sum(weight * power(0.5, extract(epoch FROM now() - at) / 3600 / {half}))
           AS score
      FROM events GROUP BY id
)
UPDATE {kind} t SET trend_score = coalesce(s.score, 0)
  FROM {kind} x LEFT JOIN scores s ON s.id = x.id
 WHERE t.id = x.id AND (s.id IS NOT NULL OR x.trend_score <> 0)
"""


async def recount(db: AsyncSession) -> None:
    for kind in ("recipe", "post"):
        await db.execute(
            text(
                _SCORE.format(
                    kind=kind,
                    hours=HOURS,
                    half=HALF_LIFE_HOURS,
                    view=VIEW,
                    like=LIKE,
                    comment=COMMENT,
                )
            )
        )
    # Hours older than the window are of no use any more.
    await db.execute(
        text("DELETE FROM view_hour WHERE hour < now() - make_interval(hours => :hours)"),
        {"hours": HOURS},
    )
    await db.commit()
