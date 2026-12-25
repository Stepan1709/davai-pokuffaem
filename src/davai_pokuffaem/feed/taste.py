"""«Для вас»: what may suit this person, judged by what they have done.

The taste is read from dishes cooked, favourites, likes, comments and one's own recipes, the
later the more. It says how near a cuisine, a kind of dish, products and an author are. To that
come attention now and freshness, so that there is something to show before a taste is known.
What the questionnaire forbids and what is known already is left out.
"""

import json
from dataclasses import dataclass
from typing import Any

from redis.asyncio import Redis
from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.types import Integer, String

from davai_pokuffaem.profiles import service as profiles

# So much of the list is made at once; scrolling goes along it.
LONGEST = 300
KEEP_SECONDS = 60 * 60
# No author three times running, and something unfamiliar in every fifth place.
IN_A_ROW = 2
EXPLORE_EVERY = 5

_SIGNALS = """
SELECT recipe_id, sum(weight * power(0.5, extract(epoch FROM now() - at) / 86400 / 60)) AS weight
  FROM (
    SELECT recipe_id, 5 AS weight, cooked_at AS at FROM cooked WHERE user_id = :viewer
    UNION ALL
    SELECT pr.recipe_id, 5, p.created_at FROM post p JOIN post_recipe pr ON pr.post_id = p.id
     WHERE p.author_id = :viewer
    UNION ALL
    SELECT recipe_id, 4, created_at FROM favorite WHERE user_id = :viewer
    UNION ALL
    SELECT recipe_id, 3, created_at FROM recipe_like WHERE user_id = :viewer
    UNION ALL
    SELECT recipe_id, 2, max(created_at) FROM comment
     WHERE author_id = :viewer AND recipe_id IS NOT NULL GROUP BY recipe_id
    UNION ALL
    SELECT pr.recipe_id, 2, l.created_at FROM post_like l
      JOIN post_recipe pr ON pr.post_id = l.post_id WHERE l.user_id = :viewer
    UNION ALL
    SELECT id, 2, created_at FROM recipe WHERE author_id = :viewer
  ) s
 WHERE at > now() - interval '180 days' GROUP BY recipe_id"""
_FORBIDDEN = "(rs.required_tags && :own_tags OR rs.required_ingredient_ids && :own_ids)"
# Shares are against the nearest one: the favourite cuisine is 1. A rare product says more than
# salt, which is in every dish.
_RANKED = f"""
WITH signal AS ({_SIGNALS}),
liked AS (
    SELECT s.weight, rs.cuisine_id, rs.dish_type_id, rs.ingredient_ids, r.author_id
      FROM signal s JOIN recipe r ON r.id = s.recipe_id JOIN recipe_search rs ON rs.recipe_id = r.id
), cuisines AS (
    SELECT cuisine_id AS id, sum(weight) / max(sum(weight)) OVER () AS share
      FROM liked WHERE cuisine_id IS NOT NULL GROUP BY cuisine_id
), types AS (
    SELECT dish_type_id AS id, sum(weight) / max(sum(weight)) OVER () AS share
      FROM liked WHERE dish_type_id IS NOT NULL GROUP BY dish_type_id
), authors AS (
    SELECT author_id AS id, sum(weight) / max(sum(weight)) OVER () AS share
      FROM liked WHERE author_id IS NOT NULL AND author_id <> :viewer GROUP BY author_id
), rarity AS (
    SELECT i AS id, ln((SELECT count(*) + 1 FROM recipe_search) / count(*)::numeric) AS idf
      FROM recipe_search, unnest(ingredient_ids) i GROUP BY i
), products AS (
    SELECT i AS id, sum(weight) / max(sum(weight)) OVER () AS share
      FROM liked, unnest(ingredient_ids) i GROUP BY i
), recipes AS (
    SELECT r.id, r.author_id, r.created_at, r.trend_score, r.hidden, r.visibility, r.slug,
           rs.cuisine_id, coalesce(c.share, 0) AS cuisine, coalesce(t.share, 0) AS type,
           coalesce(a.share, 0) AS author,
           coalesce((SELECT sum(coalesce(p.share, 0) * q.idf) / nullif(sum(q.idf), 0)
              FROM unnest(rs.ingredient_ids) i JOIN rarity q ON q.id = i
              LEFT JOIN products p ON p.id = i), 0) AS product,
           {_FORBIDDEN} AS forbidden
      FROM recipe r JOIN recipe_search rs ON rs.recipe_id = r.id
      LEFT JOIN cuisines c ON c.id = rs.cuisine_id
      LEFT JOIN types t ON t.id = rs.dish_type_id
      LEFT JOIN authors a ON a.id = r.author_id
), items AS (
    SELECT 'recipe' AS kind, r.id, r.id AS recipe_id, r.author_id, r.created_at, r.trend_score,
           r.cuisine_id, r.cuisine, r.type, r.product, r.author
      FROM recipes r JOIN "user" u ON u.id = r.author_id
     WHERE NOT r.hidden AND r.slug IS NOT NULL AND NOT u.hidden AND NOT r.forbidden
       AND r.author_id <> :viewer AND {{recipes_seen_by}}
       AND NOT EXISTS (SELECT 1 FROM cooked k WHERE k.user_id = :viewer AND k.recipe_id = r.id)
       AND NOT EXISTS (SELECT 1 FROM favorite k WHERE k.user_id = :viewer AND k.recipe_id = r.id)
       AND NOT EXISTS (
           SELECT 1 FROM recipe_like k WHERE k.user_id = :viewer AND k.recipe_id = r.id)
    UNION ALL
    -- A post is as near as the nearest of its recipes; without one, by its author and by itself.
    SELECT 'post', p.id, b.id, p.author_id, p.created_at, p.trend_score, b.cuisine_id,
           coalesce(b.cuisine, 0), coalesce(b.type, 0), coalesce(b.product, 0),
           greatest(coalesce(b.author, 0), coalesce(a.share, 0))
      FROM post p JOIN "user" u ON u.id = p.author_id
      LEFT JOIN authors a ON a.id = p.author_id
      LEFT JOIN LATERAL (
          SELECT r.* FROM post_recipe pr JOIN recipes r ON r.id = pr.recipe_id
           WHERE pr.post_id = p.id ORDER BY r.cuisine + r.product DESC, r.id LIMIT 1) b ON true
     WHERE NOT p.hidden AND NOT u.hidden AND p.author_id <> :viewer AND {{posts_seen_by}}
       AND NOT EXISTS (SELECT 1 FROM post_like k WHERE k.user_id = :viewer AND k.post_id = p.id)
       AND NOT EXISTS (SELECT 1 FROM post_recipe pr JOIN recipes r ON r.id = pr.recipe_id
                        WHERE pr.post_id = p.id AND r.forbidden)
), scored AS (
    SELECT i.*, (s.seen_at IS NOT NULL AND s.seen_at < to_timestamp(:started)) AS seen,
           0.30 * cuisine + 0.10 * type + 0.35 * product + 0.15 * author
           + 0.15 * trend_score / (trend_score + 20)
           + 0.20 * exp(-extract(epoch FROM now() - i.created_at) / 86400 / 14) AS score
      FROM items i LEFT JOIN feed_seen s
        ON s.user_id = :viewer AND s.target_type = i.kind AND s.target_id = i.id
)
SELECT o.kind, o.id, o.author_id, o.cuisine_id, o.cuisine, o.product, o.author, o.seen,
       o.trend_score, q.name AS cuisine_name, (SELECT count(*) FROM liked) AS known,
       (SELECT array_agg(n.name ORDER BY n.near DESC) FROM (
            SELECT g.name, p.share * y.idf AS near
              -- The products themselves, without the groups they belong to.
              FROM recipe_search rs JOIN ingredient g ON g.id IN (
                   SELECT ri.ingredient_id FROM recipe_ingredient ri
                    WHERE ri.revision_id = rs.revision_id)
              JOIN products p ON p.id = g.id JOIN rarity y ON y.id = g.id
             WHERE rs.recipe_id = o.recipe_id ORDER BY near DESC LIMIT 2) n) AS products
  FROM (SELECT * FROM scored ORDER BY seen, score DESC, kind, id DESC LIMIT :longest) o
  LEFT JOIN cuisine q ON q.id = o.cuisine_id
 ORDER BY o.seen, o.score DESC, o.kind, o.id DESC"""  # noqa: S608 (only constants)
_POSTS = (
    "(NOT u.closed OR EXISTS (SELECT 1 FROM follow f WHERE f.follower_id = :viewer"
    " AND f.followee_id = p.author_id AND f.status = 'active'))"
)
_RECIPES = (
    "(r.visibility = 'public' OR (r.visibility = 'followers' AND EXISTS (SELECT 1 FROM follow f"
    " WHERE f.follower_id = :viewer AND f.followee_id = r.author_id AND f.status = 'active')))"
)


@dataclass
class Pick:
    kind: str
    id: int
    # Why it is here, in words for the reader.
    reason: str


def _reason(row: Any) -> str:
    """The strongest thing that brought it here."""
    ways = {
        "product": 0.35 * float(row.product) if row.products else 0,
        "cuisine": 0.30 * float(row.cuisine) if row.cuisine_name else 0,
        "author": 0.15 * float(row.author),
    }
    best = max(ways, key=lambda way: ways[way])
    # Something in common is in almost every dish: it takes more than a trace of it.
    if ways[best] >= 0.05:
        if best == "product":
            return "Вы часто выбираете: " + ", ".join(name.lower() for name in row.products)
        if best == "cuisine":
            return f"Вам близка {row.cuisine_name} кухня"
        return "Вам нравится этот автор"
    return "Сейчас популярно" if row.trend_score > 0 else "Свежее на сайте"


def arrange(rows: list[Any]) -> list[Pick]:
    """Keep the order, but let no author take three places running and put in something new."""
    queue = list(rows)
    picks: list[Pick] = []
    last: list[int] = []
    knows = any(row.known for row in rows)
    while queue:
        fresh_authors = [
            i for i, row in enumerate(queue) if last[-IN_A_ROW:] != [row.author_id] * IN_A_ROW
        ]
        at, reason = (fresh_authors or [0])[0], ""
        if knows and (len(picks) + 1) % EXPLORE_EVERY == 0:
            unfamiliar = [
                i for i in fresh_authors or range(len(queue))
                if queue[i].cuisine_id and not queue[i].cuisine and queue[i].seen == queue[0].seen
            ]  # fmt: skip
            if unfamiliar:
                at = unfamiliar[0]
                reason = f"Попробуйте новое: {queue[at].cuisine_name} кухня"
        row = queue.pop(at)
        last.append(row.author_id)
        picks.append(Pick(row.kind, row.id, reason or _reason(row)))
    return picks


async def ranked(db: AsyncSession, viewer_id: int, started: int) -> tuple[list[Pick], bool]:
    """The list for this person as of now, and whether nothing is known of their taste."""
    own = await profiles.exclusions(db, viewer_id or None)
    rows = (
        await db.execute(
            text(_RANKED.format(recipes_seen_by=_RECIPES, posts_seen_by=_POSTS)).bindparams(
                bindparam("own_tags", sorted(own.tags) if own else [], type_=ARRAY(String)),
                bindparam("own_ids", sorted(own.products) if own else [], type_=ARRAY(Integer)),
            ),
            {"viewer": viewer_id, "started": started, "longest": LONGEST},
        )
    ).all()
    # What was seen stays below, each part arranged by itself.
    parts = [[row for row in rows if row.seen is seen] for seen in (False, True)]
    picks = [pick for part in parts for pick in arrange(part)]
    return picks, not any(row.known for row in rows)


async def listed(
    db: AsyncSession, cache: Redis, viewer_id: int, started: int, *, again: bool
) -> tuple[list[Pick], bool]:
    """The same list for all the pages of one scrolling, kept for an hour."""
    key = f"foryou:{viewer_id}:{started}"
    if again and (kept := await cache.get(key)) is not None:
        picks, cold = json.loads(kept)
        return [Pick(*pick) for pick in picks], cold
    picks, cold = await ranked(db, viewer_id, started)
    body = json.dumps([[[p.kind, p.id, p.reason] for p in picks], cold], ensure_ascii=False)
    await cache.set(key, body, ex=KEEP_SECONDS)
    return picks, cold
