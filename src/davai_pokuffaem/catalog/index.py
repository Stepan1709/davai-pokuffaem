"""Fill the search table from the published revisions, in one statement."""

from collections.abc import Sequence

from sqlalchemy import Integer, bindparam, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession

# "ё" is written as "е" in the text and in queries alike.
_FOLD = "translate(lower({}), 'ё', 'е')"

_KINDS = "concat_ws(' ', cu.name, dt.name, g.tag_names)"

# Tags and products (with their groups) of the lines that are not optional.
_REQUIRED = """
    SELECT
        (SELECT array_agg(DISTINCT t.code) FROM recipe_ingredient ri
            JOIN ingredient_tag it ON it.ingredient_id = ri.ingredient_id
            JOIN tag t ON t.id = it.tag_id
            WHERE ri.revision_id = rev.id AND NOT ri.optional) AS tags,
        (SELECT array_agg(DISTINCT x) FROM recipe_ingredient ri
            JOIN ingredient i ON i.id = ri.ingredient_id,
            LATERAL unnest(ARRAY[i.id, i.parent_id]) x
            WHERE ri.revision_id = rev.id AND NOT ri.optional AND x IS NOT NULL) AS ids
"""

_REINDEX = f"""
INSERT INTO recipe_search (
    recipe_id, revision_id, title, document, cuisine_id, dish_type_id, difficulty,
    total_minutes, kcal, protein, fat, carbs, line_count, tags, ingredient_ids, variant_kinds,
    required_tags, required_ingredient_ids
)
SELECT r.id, rev.id, rev.title,
    setweight(to_tsvector('russian', {_FOLD.format("rev.title")}), 'A')
    || setweight(to_tsvector('russian', {_FOLD.format("coalesce(w.names, '')")}), 'B')
    || setweight(to_tsvector('russian', {_FOLD.format(_KINDS)}), 'C'),
    rev.cuisine_id, rev.dish_type_id, rev.difficulty, rev.total_minutes,
    rev.kcal_total / rev.servings, rev.protein_total / rev.servings,
    rev.fat_total / rev.servings, rev.carbs_total / rev.servings,
    lc.line_count, coalesce(g.tags, '{{}}'), coalesce(w.ids, '{{}}'), coalesce(v.kinds, '{{}}'),
    coalesce(rq.tags, '{{}}'), coalesce(rq.ids, '{{}}')
FROM recipe r
JOIN recipe_revision rev ON rev.id = r.published_revision_id
LEFT JOIN cuisine cu ON cu.id = rev.cuisine_id
LEFT JOIN dish_type dt ON dt.id = rev.dish_type_id
LEFT JOIN LATERAL (
    SELECT count(*) AS line_count FROM recipe_ingredient ri WHERE ri.revision_id = rev.id
) lc ON true
LEFT JOIN LATERAL (
    SELECT array_agg(DISTINCT x.id) AS ids, string_agg(DISTINCT x.name, ' ') AS names
    FROM (
        SELECT i.id, i.name FROM recipe_ingredient ri
            JOIN ingredient i ON i.id = ri.ingredient_id WHERE ri.revision_id = rev.id
        UNION
        SELECT p.id, p.name FROM recipe_ingredient ri
            JOIN ingredient i ON i.id = ri.ingredient_id
            JOIN ingredient p ON p.id = i.parent_id WHERE ri.revision_id = rev.id
        UNION
        SELECT s.ingredient_id, s.name FROM recipe_ingredient ri
            JOIN ingredient_synonym s ON s.ingredient_id = ri.ingredient_id
            WHERE ri.revision_id = rev.id
    ) x
) w ON true
LEFT JOIN LATERAL (
    SELECT array_agg(DISTINCT t.code) AS tags, string_agg(DISTINCT t.name, ' ') AS tag_names
    FROM recipe_ingredient ri
        JOIN ingredient_tag it ON it.ingredient_id = ri.ingredient_id
        JOIN tag t ON t.id = it.tag_id
    WHERE ri.revision_id = rev.id
) g ON true
LEFT JOIN LATERAL (
    SELECT array_agg(k) AS kinds FROM json_object_keys(rev.variants) k
) v ON true
LEFT JOIN LATERAL ({_REQUIRED}) rq ON true
__WHERE__
ON CONFLICT (recipe_id) DO UPDATE SET
    revision_id = excluded.revision_id, title = excluded.title, document = excluded.document,
    cuisine_id = excluded.cuisine_id, dish_type_id = excluded.dish_type_id,
    difficulty = excluded.difficulty, total_minutes = excluded.total_minutes,
    kcal = excluded.kcal, protein = excluded.protein, fat = excluded.fat, carbs = excluded.carbs,
    line_count = excluded.line_count, tags = excluded.tags,
    ingredient_ids = excluded.ingredient_ids, variant_kinds = excluded.variant_kinds,
    required_tags = excluded.required_tags,
    required_ingredient_ids = excluded.required_ingredient_ids
"""

# In one order for everyone: recipes published at the same moment share words, and taken in
# different orders these would lock each other.
_LEXEMES = """
INSERT INTO search_lexeme (lexeme)
SELECT DISTINCT unnest(tsvector_to_array(document)) AS word FROM recipe_search {where}
ORDER BY word
ON CONFLICT DO NOTHING
"""
WORDS_OF_SOME = _LEXEMES.format(where="WHERE recipe_id = ANY(:ids)")


async def reindex(db: AsyncSession, recipe_ids: Sequence[int] | None) -> None:
    """Rebuild the rows of these recipes, or of all of them. The caller commits."""
    if recipe_ids is None:
        await db.execute(text(_REINDEX.replace("__WHERE__", "WHERE rev.servings > 0")))
        await db.execute(text(_LEXEMES.format(where="")))
        return
    ids = bindparam("ids", list(recipe_ids), type_=ARRAY(Integer))
    await db.execute(
        text(
            _REINDEX.replace("__WHERE__", "WHERE r.id = ANY(:ids) AND rev.servings > 0")
        ).bindparams(ids)
    )
    await db.execute(
        text(WORDS_OF_SOME).bindparams(bindparam("ids", list(recipe_ids), type_=ARRAY(Integer)))
    )
