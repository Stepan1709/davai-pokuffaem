"""«Для вас»: what may suit this person, judged by what they have done.

The taste is read from dishes cooked, favourites, likes, comments and one's own recipes, the
later the more. What counts is not how often something is chosen but how much more often than it
occurs on the site. It says how near a cuisine, a kind of dish, products and an author are. To that
come attention now and freshness, so that there is something to show before a taste is known.
What the questionnaire forbids and what is known already is left out.
"""

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from redis.asyncio import Redis
from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.types import Integer, String

from davai_pokuffaem.match import service as match
from davai_pokuffaem.match.scoring import Choices
from davai_pokuffaem.profiles import service as profiles

# So much of the list is made at once; scrolling goes along it.
LONGEST = 300
KEEP_SECONDS = 60 * 60
# Posts are chosen among so many of the newest and of those that gain attention now: the older
# ones would hardly get into the list, and to weigh them all is dear.
RECENT_POSTS = 3000
TRENDING_POSTS = 1000
# All guests get the same list, made anew this often.
GUESTS_SECONDS = 5 * 60
# The list of a person is made anew this often: it is the dearest question to the database.
MEMBERS_SECONDS = 10 * 60
# No author three times running, and something unfamiliar in every fifth place.
IN_A_ROW = 2
EXPLORE_EVERY = 5
# The same recipe, as itself or in a post, comes back after so many places at the earliest.
REST = 10
# Average choices added to those of the person, in the weight of the signals below.
PRIOR = 15
# From this leaning on a taste is clear; a weaker one is not made to look as strong.
CLEAR = 0.3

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
    UNION ALL
    SELECT recipe_id, 3, created_at FROM dish_opinion WHERE user_id = :viewer AND liked > 0
  ) s
 WHERE at > now() - interval '180 days' AND NOT EXISTS (SELECT 1 FROM dish_opinion o
    WHERE o.user_id = :viewer AND o.recipe_id = s.recipe_id AND o.liked < 0)
 GROUP BY recipe_id"""
# By the questionnaire, or marked as not liked on the page of taste.
_FORBIDDEN = (
    "(rs.required_tags && :own_tags OR rs.required_ingredient_ids && :own_ids"
    " OR coalesce(rs.cuisine_id = ANY(:no_cuisines), false)"
    " OR coalesce(rs.dish_type_id = ANY(:no_kinds), false))"
)


def _leaning(weight: str, count: str) -> str:
    """How much more often one chooses this than it occurs on the site: 0 is no more, up to 1.

    Without the comparison a cuisine with hundreds of recipes would look loved by everyone. A
    few made-up average choices (prior) keep one dish from deciding, and a hundredth more on
    both sides keeps what occurs once or twice from standing out.
    """
    usual = f"({count}::numeric / (SELECT total FROM site))"  # noqa: S608 (only constants)
    chosen = (
        f"((coalesce({weight}, 0) + {PRIOR} * {usual})"  # noqa: S608
        f" / ((SELECT coalesce(sum(weight), 0) FROM signal) + {PRIOR}))"
    )
    lift = f"(({chosen} + 0.01) / ({usual} + 0.01))"
    # Exact decimals are several times slower and of no use here.
    return f"greatest(0, ({lift} - 1) / ({lift} + 1))::float8"


# Leanings to a cuisine, a kind of dish and an author are against the strongest one. A rare
# product says more than salt, which is in every dish.
_RANKED = f"""
WITH signal AS MATERIALIZED ({_SIGNALS}),
site AS MATERIALIZED (
    SELECT greatest(count(*), 1) AS total,
           -- What stands out among all that gains attention now.
           (SELECT coalesce(percentile_cont(0.9) WITHIN GROUP (ORDER BY trend_score), 0) + 1
              FROM recipe WHERE trend_score > 0) AS hot
      FROM recipe_search
), chosen AS MATERIALIZED (
    SELECT s.weight, rs.recipe_id, rs.cuisine_id, rs.dish_type_id, r.author_id
      FROM signal s JOIN recipe r ON r.id = s.recipe_id JOIN recipe_search rs ON rs.recipe_id = r.id
), cuisines AS (
    SELECT q.id, {_leaning("w.weight", "n.count")} AS leaning,
           -- Hardly ever chosen, though there is something to choose.
           coalesce(w.weight, 0) / (SELECT coalesce(sum(weight), 0) + 0.001 FROM signal)
             < 0.25 * n.count / (SELECT total FROM site) AS strange
      FROM (SELECT cuisine_id, count(*) FROM recipe_search GROUP BY 1) n
      JOIN cuisine q ON q.id = n.cuisine_id AND q.code <> 'other'
      LEFT JOIN (SELECT cuisine_id, sum(weight) AS weight FROM chosen GROUP BY 1) w
        ON w.cuisine_id = n.cuisine_id
), types AS (
    SELECT n.dish_type_id AS id, {_leaning("w.weight", "n.count")} AS leaning
      FROM (SELECT dish_type_id, count(*) FROM recipe_search GROUP BY 1) n
      LEFT JOIN (SELECT dish_type_id, sum(weight) AS weight FROM chosen GROUP BY 1) w
        ON w.dish_type_id = n.dish_type_id
), authors AS (
    SELECT author_id AS id, (sum(weight) / max(sum(weight)) OVER ())::float8 AS share
      FROM chosen WHERE author_id IS NOT NULL AND author_id <> :viewer GROUP BY author_id
), lines AS MATERIALIZED (
    SELECT recipe_id, unnest(ingredient_ids) AS id FROM recipe_search
), products AS MATERIALIZED (
    SELECT n.id, ln(((SELECT total FROM site) + 1) / n.count::float8) AS idf,
           CASE WHEN n.id = ANY(:yes_ids) THEN 1
                ELSE {_leaning("w.weight", "n.count")} END AS leaning
      FROM (SELECT id, count(*) FROM lines GROUP BY id) n
      LEFT JOIN (SELECT l.id, sum(c.weight) AS weight
                   FROM chosen c JOIN lines l ON l.recipe_id = c.recipe_id GROUP BY l.id) w
        ON w.id = n.id
), nearness AS MATERIALIZED (
    SELECT l.recipe_id, sum(p.leaning * p.idf) / nullif(sum(p.idf), 0) AS product
      FROM lines l JOIN products p ON p.id = l.id GROUP BY l.recipe_id
), recipes AS MATERIALIZED (
    SELECT r.id, r.author_id, r.created_at, r.trend_score, r.hidden, r.visibility, r.slug,
           coalesce(c.strange, false) AS strange,
           CASE WHEN rs.cuisine_id = ANY(:yes_cuisines) THEN 1 ELSE
             coalesce(c.leaning / greatest((SELECT max(leaning) FROM cuisines), {CLEAR}), 0) END
             AS cuisine,
           CASE WHEN rs.dish_type_id = ANY(:yes_kinds) THEN 1 ELSE
             coalesce(t.leaning / greatest((SELECT max(leaning) FROM types), {CLEAR}), 0) END
             AS type,
           coalesce(a.share, 0) AS author,
           coalesce(n.product / nullif((SELECT max(product) FROM nearness), 0), 0) AS product,
           {_FORBIDDEN} AS forbidden, k.recipe_id IS NOT NULL AS known
      FROM recipe r JOIN recipe_search rs ON rs.recipe_id = r.id
      LEFT JOIN nearness n ON n.recipe_id = r.id
      LEFT JOIN cuisines c ON c.id = rs.cuisine_id
      LEFT JOIN types t ON t.id = rs.dish_type_id
      LEFT JOIN authors a ON a.id = r.author_id
      LEFT JOIN (SELECT recipe_id FROM cooked WHERE user_id = :viewer
                 UNION SELECT recipe_id FROM favorite WHERE user_id = :viewer
                 UNION SELECT recipe_id FROM recipe_like WHERE user_id = :viewer) k
        ON k.recipe_id = r.id
), recent AS MATERIALIZED (
    (SELECT id FROM post WHERE NOT hidden ORDER BY created_at DESC, id DESC LIMIT :recent)
    UNION
    (SELECT id FROM post WHERE NOT hidden AND trend_score > 0
      ORDER BY trend_score DESC, id DESC LIMIT :trending)
), attached AS MATERIALIZED (
    -- A post is as near as the nearest of its recipes, and half as near when that is known.
    SELECT DISTINCT ON (pr.post_id) pr.post_id, r.*, CASE WHEN r.known THEN 0.5 ELSE 1 END AS new,
           bool_or(r.forbidden) OVER (PARTITION BY pr.post_id) AS any_forbidden
      FROM recent n JOIN post_recipe pr ON pr.post_id = n.id JOIN recipes r ON r.id = pr.recipe_id
     ORDER BY pr.post_id, r.cuisine + r.product DESC, r.id
), items AS (
    SELECT 'recipe' AS kind, r.id, r.id AS recipe_id, r.author_id, r.created_at, r.trend_score,
           r.strange, r.cuisine, r.type, r.product, r.author
      FROM recipes r JOIN "user" u ON u.id = r.author_id
     WHERE NOT r.hidden AND r.slug IS NOT NULL AND NOT u.hidden AND NOT r.forbidden
       AND NOT r.known AND r.author_id <> :viewer AND {{recipes_seen_by}}
    UNION ALL
    -- Without a recipe a post goes by its author and by itself.
    SELECT 'post', p.id, b.id, p.author_id, p.created_at, p.trend_score,
           coalesce(b.strange, false), coalesce(b.cuisine * b.new, 0),
           coalesce(b.type * b.new, 0), coalesce(b.product * b.new, 0),
           greatest(coalesce(b.author, 0), coalesce(a.share, 0))
      FROM recent n JOIN post p ON p.id = n.id JOIN "user" u ON u.id = p.author_id
      LEFT JOIN authors a ON a.id = p.author_id
      LEFT JOIN attached b ON b.post_id = p.id
     WHERE NOT p.hidden AND NOT u.hidden AND p.author_id <> :viewer AND {{posts_seen_by}}
       AND NOT coalesce(b.any_forbidden, false)
       AND NOT EXISTS (SELECT 1 FROM post_like k WHERE k.user_id = :viewer AND k.post_id = p.id)
), scored AS (
    SELECT i.*, (s.seen_at IS NOT NULL AND s.seen_at < to_timestamp(:started)) AS seen,
           0.30::float8 * cuisine + 0.20::float8 * type + 0.30::float8 * product
           + 0.05::float8 * author
           + 0.10::float8 * trend_score / (trend_score + (SELECT hot FROM site))
           + 0.15::float8
             * exp(-extract(epoch FROM now() - i.created_at)::float8 / 86400 / 14) AS score
      FROM items i LEFT JOIN feed_seen s
        ON s.user_id = :viewer AND s.target_type = i.kind AND s.target_id = i.id
), best AS MATERIALIZED (
    SELECT * FROM scored ORDER BY seen, score DESC, kind, id DESC LIMIT :longest
)
SELECT o.kind, o.id, o.recipe_id, o.author_id, o.strange, o.seen,
       (SELECT count(*) FROM chosen) AS known
  FROM best o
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


def arrange(rows: list[Any]) -> list[Pick]:
    """Keep the order, but let no author take three places running, no recipe come back at once,
    and put in something unfamiliar."""
    queue = list(rows)
    picks: list[Pick] = []
    authors: list[int] = []
    recipes: list[int | None] = []
    knows = any(row.known for row in rows)

    def fits(row: Any) -> bool:
        rested = row.recipe_id is None or row.recipe_id not in recipes[-REST:]
        return rested and authors[-IN_A_ROW:] != [row.author_id] * IN_A_ROW

    while queue:
        fitting = [i for i, row in enumerate(queue) if fits(row)] or list(range(len(queue)))
        at = fitting[0]
        if knows and (len(picks) + 1) % EXPLORE_EVERY == 0:
            at = next((i for i in fitting if queue[i].strange), at)
        row = queue.pop(at)
        authors.append(row.author_id)
        recipes.append(row.recipe_id)
        picks.append(Pick(row.kind, row.id))
    return picks


def _marked(marks: dict[int, int], mark: int) -> set[int]:
    return {id_ for id_, value in marks.items() if value == mark}


async def ranked(
    db: AsyncSession,
    viewer_id: int,
    started: int,
    own: profiles.Exclusions | None,
    said: Choices,
) -> tuple[list[Pick], bool]:
    """The list for this person as of now, and whether nothing is known of their taste."""
    rows = (
        await db.execute(
            text(_RANKED.format(recipes_seen_by=_RECIPES, posts_seen_by=_POSTS)).bindparams(
                bindparam("own_tags", sorted(own.tags) if own else [], type_=ARRAY(String)),
                *[
                    bindparam(name, sorted(ids), type_=ARRAY(Integer))
                    for name, ids in {
                        "own_ids": {*(own.products if own else ()), *_marked(said.products, -1)},
                        "yes_ids": _marked(said.products, 1),
                        "yes_cuisines": _marked(said.cuisines, 1),
                        "no_cuisines": _marked(said.cuisines, -1),
                        "yes_kinds": _marked(said.kinds, 1),
                        "no_kinds": _marked(said.kinds, -1),
                    }.items()
                ],
            ),
            {
                "viewer": viewer_id,
                "started": started,
                "longest": LONGEST,
                "recent": RECENT_POSTS,
                "trending": TRENDING_POSTS,
            },
        )
    ).all()
    # What was seen stays below, each part arranged by itself.
    parts = [[row for row in rows if row.seen is seen] for seen in (False, True)]
    picks = [pick for part in parts for pick in arrange(part)]
    # Marks made by hand tell of the taste before anything is cooked.
    return picks, not said and not any(row.known for row in rows)


async def listed(
    db: AsyncSession, cache: Redis, viewer_id: int, started: int, *, again: bool
) -> tuple[list[Pick], bool]:
    """The same list for all the pages of one scrolling, kept for an hour."""
    own = await profiles.exclusions(db, viewer_id or None)
    # A changed questionnaire must tell at once: what it forbids is not shown even from a list
    # made before. Only its trace is in the key, not the answers.
    said = await match.choices(db, viewer_id)
    banned = json.dumps([sorted(own.tags), sorted(own.products)] if own else []) + json.dumps(
        [sorted(m.items()) for m in (said.cuisines, said.kinds, said.products)]
    )
    trace = hashlib.sha256(f"{viewer_id}:{banned}".encode()).hexdigest()[:16]
    key = f"picks:{viewer_id}:{started}:{trace}"
    if again and (kept := await cache.get(key)) is not None:
        picks, cold = json.loads(kept)
        return [Pick(*pick) for pick in picks], cold
    picks, cold = await ranked(db, viewer_id, started, own, said)
    body = json.dumps([[[p.kind, p.id] for p in picks], cold])
    await cache.set(key, body, ex=KEEP_SECONDS)
    return picks, cold
