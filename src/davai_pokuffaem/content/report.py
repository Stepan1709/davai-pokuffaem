"""How full the site is: what cards lack and what is covered."""

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.content.completeness import LACKS
from davai_pokuffaem.recipes import substitutions, variants

MAX_LISTED = 500


@dataclass
class Card:
    title: str
    slug: str | None
    lacks: list[str]


@dataclass
class Coverage:
    published: int
    complete: int
    cuisines: list[tuple[str, int]]
    dish_types: list[tuple[str, int]]
    restrictions: list[tuple[str, int]]
    incomplete: list[Card]


async def _incomplete(db: AsyncSession) -> list[Card]:
    """The latest text of every recipe that lacks something, published or not."""
    flags = ", ".join(f"({condition}) AS f{i}" for i, condition in enumerate(LACKS.values()))
    missing = " OR ".join(f"({condition})" for condition in LACKS.values())
    rows = await db.execute(
        text(
            f"SELECT rr.title, r.slug, {flags} FROM recipe r JOIN LATERAL ("
            "   SELECT * FROM recipe_revision WHERE recipe_id = r.id AND title <> ''"
            "   ORDER BY number DESC LIMIT 1"
            f") rr ON true WHERE {missing} ORDER BY r.id LIMIT :limit"
        ),
        {"limit": MAX_LISTED},
    )
    return [
        Card(
            row[0], row[1], [name for name, lacking in zip(LACKS, row[2:], strict=True) if lacking]
        )
        for row in rows
    ]


async def _by(db: AsyncSession, table: str) -> list[tuple[str, int]]:
    rows = await db.execute(
        text(
            f"SELECT d.name, count(rs.recipe_id) FROM {table} d"
            f" LEFT JOIN recipe_search rs ON rs.{table}_id = d.id"
            " AND rs.recipe_id IN (SELECT id FROM recipe WHERE NOT hidden)"
            " GROUP BY d.id, d.name, d.position ORDER BY d.position, d.id"
        )
    )
    return [(name, count) for name, count in rows]


async def build(db: AsyncSession) -> Coverage:
    complete = " AND ".join(f"NOT ({condition})" for condition in LACKS.values())
    totals = (
        await db.execute(
            text(
                f"SELECT count(*), count(*) FILTER (WHERE {complete}) FROM recipe r"
                " JOIN recipe_revision rr ON rr.id = r.published_revision_id WHERE NOT r.hidden"
            )
        )
    ).one()
    forbidden = await substitutions.bans(db)
    restrictions = []
    for kind, name in variants.KINDS.items():
        # Suits as it is, or with the replacements of the variant.
        count = await db.scalar(
            text(
                "SELECT count(*) FROM recipe_search rs JOIN recipe r ON r.id = rs.recipe_id"
                " WHERE NOT r.hidden AND (NOT rs.required_tags && CAST(:banned AS varchar[])"
                " OR :kind = ANY(rs.variant_kinds))"
            ),
            {"banned": sorted(forbidden.get(kind, frozenset())), "kind": kind},
        )
        restrictions.append((name, int(count or 0)))
    return Coverage(
        totals[0],
        totals[1],
        await _by(db, "cuisine"),
        await _by(db, "dish_type"),
        restrictions,
        await _incomplete(db),
    )
