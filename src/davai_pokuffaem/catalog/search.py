"""Search and filters over `recipe_search`. Whatever the engine, callers use `run`."""

import re
from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import Integer, String, bindparam, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.ingredients import service as products
from davai_pokuffaem.profiles import service as profiles

PAGE = 20
MAX_WORDS = 6
MAX_PRODUCTS = 15
MIN_TYPO_LENGTH = 4
HAVE_LIMIT = 300
SORTS = ("new", "fast", "relevance")
_CURSOR = re.compile(r"[0-9]{1,10}(\.[0-9]{1,10})?:[0-9]{1,10}|[0-9]{1,10}")
_WORD = re.compile(r"[a-zа-яё0-9]+")

# Fixed pieces of SQL, chosen by the code; values always go as parameters.
_NEAREST = text(
    """
    SELECT lexeme FROM search_lexeme
    WHERE abs(length(lexeme) - length(:w)) <= 2 AND levenshtein(lexeme, :w) <= :limit
    ORDER BY levenshtein(lexeme, :w), similarity(lexeme, :w) DESC, lexeme LIMIT 1
    """
)


@dataclass
class Query:
    q: str = ""
    cuisine: str = ""
    dish_type: str = ""
    difficulty: str = ""
    max_minutes: int | None = None
    ranges: dict[str, int | None] = field(default_factory=dict)
    exclude: str = ""
    diet: str = ""
    without: str = ""
    have: str = ""
    sort: str = ""
    cursor: str = ""
    page: int = 1
    show_all: bool = False


@dataclass
class Card:
    title: str
    slug: str
    minutes: int | None
    kcal: Decimal
    cuisine: str
    difficulty: str
    # "2 из 5" when searching by what is at hand.
    have: str = ""
    problems: list[str] = field(default_factory=list)


@dataclass
class Result:
    cards: list[Card]
    next_cursor: str = ""
    next_page: int = 0
    # Hidden by the questionnaire of the signed-in user.
    personal: bool = False
    sort: str = ""
    unknown_have: list[str] = field(default_factory=list)
    # Products asked for both at hand and excluded: they count only as excluded.
    conflicts: list[str] = field(default_factory=list)


async def _stems(db: AsyncSession, text_: str) -> list[str]:
    """The stems of the query; a stem no recipe has is replaced by the nearest one."""
    stems: list[str] = []
    folded = text_.lower().replace("ё", "е")
    for word in _WORD.findall(folded)[:MAX_WORDS]:
        rows = (
            await db.execute(
                text(
                    "SELECT s.lexeme, EXISTS (SELECT 1 FROM search_lexeme l"
                    " WHERE l.lexeme = s.lexeme) FROM (SELECT unnest(tsvector_to_array("
                    "to_tsvector('russian', :w))) AS lexeme) s"
                ),
                {"w": word},
            )
        ).all()
        for lexeme, known in rows:
            if known or len(word) < MIN_TYPO_LENGTH:
                stems.append(lexeme)
                continue
            # One misprint in a word: a stem differs by one letter, two when it is long.
            limit = 2 if len(lexeme) >= 5 else 1
            near = await db.scalar(_NEAREST, {"w": lexeme, "limit": limit})
            stems.append(near or lexeme)
    return stems


def _tsquery(stems: list[str]) -> str:
    return " & ".join("'" + s.replace("\\", "").replace("'", "''") + "'" for s in stems)


async def _products(
    db: AsyncSession, names: str, user_id: int | None
) -> tuple[list[int], list[str]]:
    found: list[int] = []
    unknown: list[str] = []
    for line in re.split(r"[\n,;]+", names)[:MAX_PRODUCTS]:
        line = line.strip()
        if not line:
            continue
        product = await products.find(db, line, user_id)
        if product is None:
            unknown.append(line[:60])
        else:
            found.append(product.id)
    return found, unknown


async def _names(db: AsyncSession, ids: list[int]) -> list[str]:
    if not ids:
        return []
    found = await db.scalars(
        text(
            "SELECT name FROM ingredient WHERE id = ANY(:ids) ORDER BY name_normalized"
        ).bindparams(ids=ids)
    )
    return list(found)


def _cursor(sort: str, cursor: str) -> dict[str, object] | None:
    if not cursor or not _CURSOR.fullmatch(cursor):
        return None
    if sort == "new":
        return {"cid": int(cursor)} if ":" not in cursor else None
    if ":" not in cursor:
        return None
    key, _, last = cursor.partition(":")
    return {"ck": Decimal(key) if sort == "relevance" else int(key), "cid": int(last)}


async def run(db: AsyncSession, query: Query, user_id: int | None) -> Result:
    conditions = [
        "NOT r.hidden",
        "r.published_revision_id = rs.revision_id",
    ]
    params: dict[str, object] = {}
    arrays: dict[str, type] = {}

    def bind(name: str, value: object, kind: type | None = None) -> str:
        params[name] = value
        if kind is not None:
            arrays[name] = kind
        return f":{name}"

    stems = await _stems(db, query.q) if query.q.strip() else []
    if query.q.strip() and not stems:
        return Result([], sort=query.sort)
    if stems:
        conditions.append(f"rs.document @@ to_tsquery('simple', {bind('tsq', _tsquery(stems))})")
    if query.cuisine:
        code = bind("cuisine", query.cuisine)
        conditions.append(f"rs.cuisine_id = (SELECT id FROM cuisine WHERE code = {code})")
    if query.dish_type:
        code = bind("dish", query.dish_type)
        conditions.append(f"rs.dish_type_id = (SELECT id FROM dish_type WHERE code = {code})")
    if query.difficulty:
        conditions.append(f"rs.difficulty = {bind('difficulty', query.difficulty)}")
    if query.max_minutes is not None:
        conditions.append(f"rs.total_minutes <= {bind('max_minutes', query.max_minutes)}")
    for key in ("kcal", "protein", "fat", "carbs"):
        low, high = query.ranges.get(f"{key}_min"), query.ranges.get(f"{key}_max")
        if low is not None:
            conditions.append(f"rs.{key} >= {bind(key + '_min', low)}")
        if high is not None:
            conditions.append(f"rs.{key} <= {bind(key + '_max', high)}")
    if query.without:
        conditions.append(f"rs.variant_kinds @> {bind('without', [query.without], str)}")

    banned_tags: set[str] = set()
    if query.diet:
        banned_tags |= set(
            (
                await db.scalars(
                    text(
                        "SELECT t.code FROM diet_ban b JOIN tag t ON t.id = b.tag_id"
                        " WHERE b.diet_code = :diet"
                    ),
                    {"diet": query.diet},
                )
            ).all()
        )
    excluded, _ = await _products(db, query.exclude, user_id)
    banned_ids = set(excluded)

    own = await profiles.exclusions(db, user_id)
    personal = False
    if own and not query.show_all:
        banned_tags |= set(own.tags)
        banned_ids |= set(own.products)
        personal = True
    if banned_tags:
        conditions.append(f"NOT rs.tags && {bind('banned_tags', sorted(banned_tags), str)}")
    if banned_ids:
        conditions.append(f"NOT rs.ingredient_ids && {bind('banned_ids', sorted(banned_ids), int)}")

    have_ids, unknown_have = await _products(db, query.have, user_id)
    conflicts = await _names(db, [i for i in have_ids if i in set(excluded)])
    have_ids = [i for i in have_ids if i not in set(excluded)]
    if query.have.strip() and not have_ids:
        return Result(
            [], personal=personal, unknown_have=unknown_have, sort=query.sort, conflicts=conflicts
        )

    where = " AND ".join(conditions)
    columns = (
        "rs.recipe_id, rs.title, r.slug, rs.total_minutes, rs.kcal, rs.difficulty, rs.tags,"
        " rs.ingredient_ids, coalesce(cu.name, '') AS cuisine, rs.line_count"
    )
    source = (
        "FROM recipe_search rs JOIN recipe r ON r.id = rs.recipe_id"
        " LEFT JOIN cuisine cu ON cu.id = rs.cuisine_id"
    )
    result = Result([], personal=personal, unknown_have=unknown_have, conflicts=conflicts)
    if have_ids:
        page = max(1, query.page)
        sql = text(
            f"SELECT * FROM (SELECT {columns}, (SELECT count(*) FROM recipe_ingredient ri"
            " JOIN ingredient i ON i.id = ri.ingredient_id WHERE ri.revision_id = rs.revision_id"
            " AND (i.id = ANY(:have) OR i.parent_id = ANY(:have))) AS got "
            f"{source} WHERE {where} AND rs.ingredient_ids && :have) t"
            " ORDER BY t.got::float / greatest(t.line_count, 1) DESC, t.got DESC,"
            " t.recipe_id DESC LIMIT :limit OFFSET :offset"
        )
        params |= {"have": sorted(have_ids), "limit": PAGE + 1, "offset": (page - 1) * PAGE}
        arrays["have"] = int
        sort = "have"
    else:
        sort = query.sort if query.sort in SORTS else ("relevance" if stems else "new")
        if sort == "relevance" and not stems:
            sort = "new"
        rank = (
            "round(ts_rank(rs.document, to_tsquery('simple', :tsq))::numeric, 4)"
            if stems
            else "0::numeric"
        )
        keyset = _cursor(sort, query.cursor)
        outer = ""
        if keyset is not None:
            params |= keyset
            outer = {
                "new": "WHERE t.recipe_id < :cid",
                "fast": "WHERE (t.mk > :ck OR (t.mk = :ck AND t.recipe_id < :cid))",
                "relevance": "WHERE (t.rk < :ck OR (t.rk = :ck AND t.recipe_id < :cid))",
            }[sort]
        order = {
            "new": "t.recipe_id DESC",
            "fast": "t.mk, t.recipe_id DESC",
            "relevance": "t.rk DESC, t.recipe_id DESC",
        }[sort]
        sql = text(
            f"SELECT * FROM (SELECT {columns}, {rank} AS rk,"
            " coalesce(rs.total_minutes, 1000000) AS mk "
            f"{source} WHERE {where}) t {outer} ORDER BY {order} LIMIT :limit"
        )
        params["limit"] = PAGE + 1
    statement = sql.bindparams(
        *[
            bindparam(name, params[name], type_=ARRAY(Integer if kind is int else String))
            for name, kind in arrays.items()
        ]
    )
    rows = (
        (await db.execute(statement, {k: v for k, v in params.items() if k not in arrays}))
        .mappings()
        .all()
    )
    more = len(rows) > PAGE
    rows = rows[:PAGE]
    result.sort = sort
    if more and rows:
        last = rows[-1]
        if sort == "have":
            result.next_page = max(1, query.page) + 1
        elif sort == "new":
            result.next_cursor = str(last["recipe_id"])
        else:
            key = last["mk"] if sort == "fast" else last["rk"]
            result.next_cursor = f"{key}:{last['recipe_id']}"
    for row in rows:
        card = Card(
            row["title"],
            row["slug"],
            row["total_minutes"],
            row["kcal"],
            row["cuisine"],
            row["difficulty"] or "",
        )
        if sort == "have":
            card.have = f"{row['got']} из {row['line_count']}"
        if own and query.show_all:
            card.problems = _problems(own, row["tags"], row["ingredient_ids"])
        result.cards.append(card)
    return result


def _problems(own: profiles.Exclusions, tags: list[str], ids: list[int]) -> list[str]:
    reasons = [reason for code, reason in own.tags.items() if code in tags]
    reasons += [f"вы не любите «{name}»" for i, name in own.products.items() if i in ids]
    return reasons
