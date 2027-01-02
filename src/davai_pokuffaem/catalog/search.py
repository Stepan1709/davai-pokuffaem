"""Search and filters over `recipe_search`. Whatever the engine, callers use `run`."""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sqlalchemy import Integer, String, bindparam, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.ingredients import service as products
from davai_pokuffaem.people import visibility
from davai_pokuffaem.profiles import service as profiles

PAGE = 20
MAX_WORDS = 6
MAX_PRODUCTS = 15
MIN_TYPO_LENGTH = 4
HAVE_LIMIT = 300
SORTS = ("new", "fast", "relevance", "popular", "liked", "match")
# Sorts by a counter of the recipe: the column it reads, biggest first.
_COUNTED = {"popular": "vk", "liked": "lk", "match": "pk"}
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
    # Only dishes with little energy and carbohydrate and much protein, as the settings say.
    sporty: bool = False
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
    # Only the recipes of this author: the list on a profile.
    author_id: int | None = None
    # Only these recipes, as the feed asks for its page.
    recipe_ids: tuple[int, ...] = ()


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
    # What the author's replacements change for this search: "Молоко → Соевое молоко".
    swaps: list[str] = field(default_factory=list)
    views: int = 0
    likes: int = 0
    # How well it suits the reader, in percent; personal, so added after the shared cache.
    match: int | None = None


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


async def by_ids(
    db: AsyncSession, recipe_ids: Sequence[int], viewer_id: int | None
) -> dict[int, Card]:
    """The cards of the recipes this viewer may see, by their numbers."""
    ids = list(dict.fromkeys(recipe_ids))
    found: dict[str, Card] = {}
    for start in range(0, len(ids), PAGE):
        query = Query(recipe_ids=tuple(ids[start : start + PAGE]), show_all=True)
        found |= {card.slug: card for card in (await run(db, query, viewer_id)).cards}
    rows = await db.execute(text("SELECT id, slug FROM recipe WHERE id = ANY(:ids)"), {"ids": ids})
    return {recipe_id: found[slug] for recipe_id, slug in rows if slug in found}


async def run(
    db: AsyncSession, query: Query, user_id: int | None, percents: dict[int, int] | None = None
) -> Result:
    """`percents` tells how well each recipe suits the reader, for the order "match"."""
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
    if query.sporty:
        conditions.append("rs.revision_id IN (SELECT id FROM recipe_revision WHERE sporty)")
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
    # Recipes for followers only: for the author and the people who follow them.
    conditions.append(visibility.visible_sql("r", bind("viewer", user_id)))
    if query.author_id is not None:
        conditions.append(f"r.author_id = {bind('author', query.author_id)}")
    if query.recipe_ids:
        conditions.append(f"r.id = ANY({bind('only', list(query.recipe_ids), int)})")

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
    have_ids, unknown_have = await _products(db, query.have, user_id)
    conflicts = await _names(db, [i for i in have_ids if i in set(excluded)])
    have_ids = [i for i in have_ids if i not in set(excluded)]

    bans = _Bans(tags=banned_tags, ids=set(excluded))
    own = await profiles.exclusions(db, user_id)
    personal = False
    if own and not query.show_all:
        # The profile speaks for the reader; what is at hand may be cooked for someone else.
        bans.own_tags, bans.own_ids, bans.allowed = set(own.tags), set(own.products), set(have_ids)
        personal = True
    if bans:
        for name, values, kind in bans.arrays():
            bind(name, values, kind)
        # A banned line is fine when the author gave a safe replacement for it.
        conditions.append(f"(NOT {_TOUCHED} OR NOT EXISTS ({_UNREPLACED}))")

    if query.have.strip() and not have_ids:
        return Result(
            [], personal=personal, unknown_have=unknown_have, sort=query.sort, conflicts=conflicts
        )

    where = " AND ".join(conditions)
    columns = (
        "rs.recipe_id, rs.revision_id, rs.title, r.slug, rs.total_minutes, rs.kcal,"
        " rs.difficulty, rs.required_tags AS tags,"
        " rs.required_ingredient_ids AS ingredient_ids, coalesce(cu.name, '') AS cuisine,"
        " rs.line_count, r.view_count AS vk, r.like_count AS lk"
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
        if (sort == "relevance" and not stems) or (sort == "match" and percents is None):
            sort = "new"
        suits = "0"
        if sort == "match" and percents is not None:
            params["suit_ids"], params["suits"] = list(percents), list(percents.values())
            arrays |= {"suit_ids": int, "suits": int}
            source += " LEFT JOIN unnest(:suit_ids, :suits) AS m (id, pk) ON m.id = rs.recipe_id"
            suits = "coalesce(m.pk, 0)"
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
                "popular": "WHERE (t.vk < :ck OR (t.vk = :ck AND t.recipe_id < :cid))",
                "liked": "WHERE (t.lk < :ck OR (t.lk = :ck AND t.recipe_id < :cid))",
                "match": "WHERE (t.pk < :ck OR (t.pk = :ck AND t.recipe_id < :cid))",
            }[sort]
        order = {
            "new": "t.recipe_id DESC",
            "fast": "t.mk, t.recipe_id DESC",
            "relevance": "t.rk DESC, t.recipe_id DESC",
            "popular": "t.vk DESC, t.recipe_id DESC",
            "liked": "t.lk DESC, t.recipe_id DESC",
            "match": "t.pk DESC, t.recipe_id DESC",
        }[sort]
        sql = text(
            f"SELECT * FROM (SELECT {columns}, {rank} AS rk, {suits} AS pk,"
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
            key = last[_COUNTED.get(sort, "mk" if sort == "fast" else "rk")]
            result.next_cursor = f"{key}:{last['recipe_id']}"
    swaps = await _swaps(db, [row["revision_id"] for row in rows], bans) if bans else {}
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
        card.swaps = swaps.get(row["revision_id"], [])
        card.views, card.likes = row["vk"], row["lk"]
        if own and query.show_all:
            card.problems = _problems(own, row["tags"], row["ingredient_ids"])
        result.cards.append(card)
    return result


@dataclass
class _Bans:
    """What a line must not have: from this search, and from the profile unless allowed."""

    tags: set[str]
    ids: set[int]
    own_tags: set[str] = field(default_factory=set)
    own_ids: set[int] = field(default_factory=set)
    # Products at hand: the profile does not ban them.
    allowed: set[int] = field(default_factory=set)

    def __bool__(self) -> bool:
        return bool(self.tags or self.ids or self.own_tags or self.own_ids)

    def arrays(self) -> list[tuple[str, list[Any], type]]:
        return [
            ("banned_tags", sorted(self.tags), str),
            ("banned_ids", sorted(self.ids), int),
            ("own_tags", sorted(self.own_tags), str),
            ("own_ids", sorted(self.own_ids), int),
            ("allowed", sorted(self.allowed), int),
        ]


def _is(alias: str, ids: str) -> str:
    """The product or its general product is one of these. Never NULL."""
    return f"({alias}.id = ANY(:{ids}) OR coalesce({alias}.parent_id = ANY(:{ids}), false))"


def _tagged(alias: str, tags: str) -> str:
    return (
        "EXISTS (SELECT 1 FROM ingredient_tag it JOIN tag t ON t.id = it.tag_id"
        f" WHERE it.ingredient_id = {alias}.id AND t.code = ANY(:{tags}))"
    )


# Does a product break the search: by itself, by its general product or by a tag.
# A product at hand breaks the profile no more, but still the diet and exclusions of the search.
def _banned(alias: str) -> str:
    return (
        f"({_is(alias, 'banned_ids')} OR {_tagged(alias, 'banned_tags')}"
        f" OR (({_is(alias, 'own_ids')} OR {_tagged(alias, 'own_tags')})"
        f" AND NOT {_is(alias, 'allowed')}))"
    )


# Optional lines can be left out, so restrictions look at the required ones only.
_TOUCHED = (
    "(rs.required_tags && :banned_tags OR rs.required_ingredient_ids && :banned_ids"
    " OR rs.required_tags && :own_tags OR rs.required_ingredient_ids && :own_ids)"
)
# A safe active replacement of a line: another product that breaks nothing, or no product.
_SAFE = (
    "SELECT 1 FROM substitution s LEFT JOIN ingredient si ON si.id = s.ingredient_id"
    " WHERE s.revision_id = ri.revision_id AND s.line_key = ri.line_key AND s.status = 'active'"
    f" AND (s.ingredient_id IS NULL OR NOT {_banned('si')})"
)
_UNREPLACED = (
    "SELECT 1 FROM recipe_ingredient ri JOIN ingredient i ON i.id = ri.ingredient_id"
    f" WHERE ri.revision_id = rs.revision_id AND NOT ri.optional AND {_banned('i')}"
    f" AND NOT EXISTS ({_SAFE})"
)
_SWAPS = text(
    "SELECT * FROM ("
    "SELECT DISTINCT ON (ri.id) ri.revision_id, ri.position, i.name AS old, si.name AS new,"
    " false AS optional"
    " FROM recipe_ingredient ri JOIN ingredient i ON i.id = ri.ingredient_id"
    " JOIN substitution s ON s.revision_id = ri.revision_id AND s.line_key = ri.line_key"
    " LEFT JOIN ingredient si ON si.id = s.ingredient_id"
    f" WHERE ri.revision_id = ANY(:revisions) AND NOT ri.optional AND {_banned('i')}"
    " AND s.status = 'active'"
    f" AND (s.ingredient_id IS NULL OR NOT {_banned('si')})"
    " ORDER BY ri.id, s.id) safe"
    " UNION ALL"
    " SELECT ri.revision_id, ri.position, i.name, NULL, true"
    " FROM recipe_ingredient ri JOIN ingredient i ON i.id = ri.ingredient_id"
    f" WHERE ri.revision_id = ANY(:revisions) AND ri.optional AND {_banned('i')}"
)


async def _swaps(db: AsyncSession, revision_ids: list[int], bans: _Bans) -> dict[int, list[str]]:
    """The replacements that make each recipe fit, in the order of its lines."""
    if not revision_ids:
        return {}
    rows = await db.execute(
        _SWAPS.bindparams(
            bindparam("revisions", revision_ids, type_=ARRAY(Integer)),
            *[
                bindparam(name, values, type_=ARRAY(Integer if kind is int else String))
                for name, values, kind in bans.arrays()
            ],
        )
    )
    found: dict[int, list[tuple[int, str]]] = {}
    for revision_id, position, old, new, optional in rows:
        if optional:
            note = f"без «{old}» (по желанию)"
        else:
            note = f"{old} → {new}" if new else f"без «{old}»"
        found.setdefault(revision_id, []).append((position, note))
    return {key: [text_ for _, text_ in sorted(items)] for key, items in found.items()}


def _problems(own: profiles.Exclusions, tags: list[str], ids: list[int]) -> list[str]:
    reasons = [reason for code, reason in own.tags.items() if code in tags]
    reasons += [f"вы не любите «{name}»" for i, name in own.products.items() if i in ids]
    return reasons
