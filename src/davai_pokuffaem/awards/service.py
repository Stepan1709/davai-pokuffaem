"""What is awarded, for how much, and who has it.

The worker counts everyone now and then; one's own page counts its owner at once. A level once
reached stays, whatever is deleted later, so what counts is chosen to be hard to fake: only
different recipes and records, and nothing done to one's own things.
"""

from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.awards.models import Award
from davai_pokuffaem.core import notifications

LEVELS = {1: "бронза", 2: "серебро", 3: "золото"}


@dataclass(frozen=True)
class Kind:
    title: str
    # What is counted, for the owner's progress.
    what: str
    steps: tuple[int, int, int]
    # SQL giving (user_id, value); {me} is a condition on the column named in it.
    count: str


# Placed for one person or for everyone.
_ONE = "(CAST(:person AS integer) IS NULL OR {column} = :person)"


def _me(column: str) -> str:
    return _ONE.format(column=column)


AWARDS: dict[str, Kind] = {
    "recipes": Kind(
        "Автор рецептов",
        "опубликованные рецепты",
        (1, 10, 50),
        f"""SELECT author_id AS user_id, count(*) AS value FROM recipe
             WHERE published_revision_id IS NOT NULL AND NOT hidden AND visibility <> 'hidden'
               AND author_id IS NOT NULL AND {_me("author_id")} GROUP BY author_id""",  # noqa: S608
    ),
    "cooked": Kind(
        "Повар",
        "разные приготовленные блюда",
        (5, 25, 100),
        f"""SELECT user_id, count(*) AS value FROM (
               SELECT user_id, recipe_id FROM cooked
               UNION SELECT p.author_id, pr.recipe_id FROM post p
                 JOIN post_recipe pr ON pr.post_id = p.id WHERE NOT p.hidden) d
             WHERE {_me("user_id")} GROUP BY user_id""",  # noqa: S608
    ),
    "posts": Kind(
        "Рассказчик",
        "посты",
        (5, 25, 100),
        f"""SELECT author_id AS user_id, count(*) AS value FROM post
             WHERE NOT hidden AND {_me("author_id")} GROUP BY author_id""",  # noqa: S608
    ),
    "comments": Kind(
        "Собеседник",
        "чужие записи с вашими комментариями",
        (10, 50, 200),
        f"""SELECT c.author_id AS user_id, count(DISTINCT (c.recipe_id, c.post_id)) AS value
              FROM comment c LEFT JOIN recipe r ON r.id = c.recipe_id
              LEFT JOIN post p ON p.id = c.post_id
             WHERE NOT c.hidden
               AND coalesce(r.author_id, p.author_id) IS DISTINCT FROM c.author_id
               AND {_me("c.author_id")} GROUP BY c.author_id""",  # noqa: S608
    ),
    "likes_given": Kind(
        "Добрая душа",
        "лайки, которые вы поставили другим",
        (25, 100, 500),
        f"""SELECT user_id, count(*) AS value FROM (
               SELECT l.user_id, r.author_id FROM recipe_like l JOIN recipe r ON r.id = l.recipe_id
               UNION ALL
               SELECT l.user_id, p.author_id FROM post_like l JOIN post p ON p.id = l.post_id
               UNION ALL
               SELECT l.user_id, c.author_id FROM comment_like l
                 JOIN comment c ON c.id = l.comment_id) x
             WHERE author_id IS DISTINCT FROM user_id AND {_me("user_id")}
             GROUP BY user_id""",  # noqa: S608
    ),
    "likes_received": Kind(
        "Любимец публики",
        "лайки, которые поставили вам",
        (25, 250, 1000),
        f"""SELECT author_id AS user_id, count(*) AS value FROM (
               SELECT l.user_id, r.author_id FROM recipe_like l JOIN recipe r ON r.id = l.recipe_id
                WHERE NOT r.hidden
               UNION ALL
               SELECT l.user_id, p.author_id FROM post_like l JOIN post p ON p.id = l.post_id
                WHERE NOT p.hidden
               UNION ALL
               SELECT l.user_id, c.author_id FROM comment_like l
                 JOIN comment c ON c.id = l.comment_id WHERE NOT c.hidden) x
             WHERE author_id IS NOT NULL AND author_id <> user_id AND {_me("author_id")}
             GROUP BY author_id""",  # noqa: S608
    ),
    "views": Kind(
        "На виду",
        "просмотры ваших рецептов и постов",
        (100, 1000, 10_000),
        f"""SELECT author_id AS user_id, sum(view_count) AS value FROM (
               SELECT author_id, view_count FROM recipe WHERE NOT hidden
               UNION ALL SELECT author_id, view_count FROM post WHERE NOT hidden) x
             WHERE author_id IS NOT NULL AND {_me("author_id")} GROUP BY author_id""",  # noqa: S608
    ),
    "followers": Kind(
        "Популярность",
        "подписчики",
        (10, 100, 1000),
        f"""SELECT followee_id AS user_id, count(*) AS value FROM follow
             WHERE status = 'active' AND {_me("followee_id")} GROUP BY followee_id""",  # noqa: S608
    ),
    # Of finished challenges only: until then a result can still be lost.
    "challenges": Kind(
        "Участник челленджей",
        "пройденные челленджи",
        (1, 5, 15),
        f"""SELECT x.user_id, count(*) AS value FROM challenge_result x
              JOIN challenge c ON c.id = x.challenge_id
             WHERE x.done AND c.settled_at IS NOT NULL AND {_me("x.user_id")}
             GROUP BY x.user_id""",  # noqa: S608
    ),
}

# Of two counts at the same moment only one raises the level, so it is told once.
_GIVE = """
INSERT INTO award (user_id, code, level)
SELECT user_id, :code, CASE WHEN value >= :gold THEN 3 WHEN value >= :silver THEN 2 ELSE 1 END
  FROM ({count}) counted WHERE value >= :bronze
ON CONFLICT (user_id, code) DO UPDATE SET level = excluded.level, reached_at = now()
 WHERE award.level < excluded.level
RETURNING user_id, level"""


async def _give(db: AsyncSession, person_id: int | None) -> None:
    """Raise the levels reached by one person or by everyone, and tell them."""
    new: dict[int, list[str]] = {}
    for code, kind in AWARDS.items():
        bronze, silver, gold = kind.steps
        rows = await db.execute(
            text(_GIVE.format(count=kind.count)),
            {"person": person_id, "code": code, "bronze": bronze, "silver": silver, "gold": gold},
        )
        for user_id, level in rows:
            new.setdefault(user_id, []).append(f"«{kind.title}» ({LEVELS[level]})")
    handles = await _handles(db, list(new))
    for user_id, names in new.items():
        start = "Новая награда" if len(names) == 1 else "Новые награды"
        notifications.add(db, user_id, f"{start}: {', '.join(names)}.", f"/u/{handles[user_id]}")
    await db.commit()


async def _handles(db: AsyncSession, ids: list[int]) -> dict[int, str]:
    if not ids:
        return {}
    rows = await db.execute(
        text('SELECT id, handle FROM "user" WHERE id = ANY(:ids)'), {"ids": ids}
    )
    return {row[0]: row[1] for row in rows}


async def give_all(db: AsyncSession) -> None:
    await _give(db, None)


@dataclass
class Earned:
    code: str
    title: str
    level: int
    level_name: str


@dataclass
class Progress:
    code: str
    title: str
    what: str
    value: int
    level: int
    # What the next level asks for; nothing after gold.
    next: int | None


async def earned(db: AsyncSession, user_id: int) -> list[Earned]:
    """The highest first, equal ones in the order of the list."""
    levels = {a.code: a.level for a in await db.scalars(select(Award).filter_by(user_id=user_id))}
    found = [
        Earned(code, kind.title, levels[code], LEVELS[levels[code]])
        for code, kind in AWARDS.items()
        if code in levels
    ]
    return sorted(found, key=lambda award: -award.level)


async def progress(db: AsyncSession, user_id: int) -> list[Progress]:
    """For the owner: how far every award is. What is reached by now is given at once."""
    await _give(db, user_id)
    levels = {award.code: award.level for award in await earned(db, user_id)}
    found = []
    for code, kind in AWARDS.items():
        row = (await db.execute(text(kind.count), {"person": user_id})).first()
        level = levels.get(code, 0)
        found.append(
            Progress(
                code,
                kind.title,
                kind.what,
                int(row.value) if row else 0,
                level,
                kind.steps[level] if level < len(kind.steps) else None,
            )
        )
    return found


async def exported(db: AsyncSession, user_id: int) -> list[dict[str, str]]:
    return [{"title": a.title, "level": a.level_name} for a in await earned(db, user_id)]
