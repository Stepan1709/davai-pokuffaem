"""The public page of a recipe and its schema.org markup."""

import json
from dataclasses import dataclass
from decimal import Decimal
from urllib.parse import urlencode

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.content.completeness import COMPLETE
from davai_pokuffaem.core.cache import DIRECTORY, CacheVersion
from davai_pokuffaem.core.storage import Storage
from davai_pokuffaem.ingredients.models import Ingredient, Unit
from davai_pokuffaem.recipes import photos, service, variants
from davai_pokuffaem.recipes.models import Recipe, RecipeRevision, Substitution
from davai_pokuffaem.recipes.nutrition import Facts, Nutrition

TWO = Decimal("0.01")


def number(value: Decimal, *, comma: bool = True) -> str:
    """Up to two decimals, without trailing zeros: 200, 0,5."""
    text = f"{value.quantize(TWO).normalize():f}"
    return text.replace(".", ",") if comma else text


@dataclass
class PageLine:
    name: str
    quantity: str
    unit: str
    grams: str
    group: str
    optional: bool
    to_taste: bool


@dataclass
class PagePhoto:
    medium: str
    large: str
    width: int
    height: int


@dataclass
class PageStep:
    text: str
    minutes: int | None
    photo: str | None
    photo_large: str | None


@dataclass
class VariantView:
    name: str
    # "Грецкий орех: вместо него семечки", with who made it.
    changes: list[str]
    per_serving: Facts
    missing: tuple[str, ...]


@dataclass
class Tag:
    """A word about the dish that opens the catalog filtered by it."""

    label: str
    link: str


def _tags(
    dish_type: tuple[str, str], cuisine: tuple[str, str], difficulty: tuple[str, str]
) -> list[Tag]:
    """Each pair is (code, name); a tag the recipe does not have is left out."""
    tags = []
    for key, (code, name), label in (
        ("dish_type", dish_type, dish_type[1]),
        ("cuisine", cuisine, f"{cuisine[1]} кухня"),
        ("difficulty", difficulty, difficulty[1]),
    ):
        if code and name:
            tags.append(Tag(label, "/catalog?" + urlencode({key: code})))
    return tags


@dataclass
class Page:
    recipe_id: int
    revision_id: int
    dish_type_id: int | None
    # An incomplete card is kept out of search engines.
    complete: bool
    title: str
    description: str
    cuisine: str
    dish_type: str
    difficulty: str
    servings: int
    base_servings: int
    active_minutes: int | None
    total_minutes: int | None
    lines: list[PageLine]
    steps: list[PageStep]
    photos: list[PagePhoto]
    per_serving: Facts
    per_100g: Facts | None
    whole: Facts
    missing: tuple[str, ...]
    markup: str
    sporty: bool
    tags: list[Tag]
    variants: list[VariantView]


def _stored(revision: RecipeRevision) -> Nutrition:
    total = Facts(
        revision.kcal_total, revision.protein_total, revision.fat_total, revision.carbs_total
    )
    return Nutrition(total, revision.weight_g or Decimal(0), tuple(revision.nutrition_missing))


def _minutes(value: int | None) -> str | None:
    return f"PT{value}M" if value else None


def _markup(
    revision: RecipeRevision,
    lines: list[tuple[str, Decimal | None, str]],
    stored: Nutrition,
    cuisine: str,
    dish_type: str,
    images: list[str],
) -> str:
    data: dict[str, object] = {
        "@context": "https://schema.org",
        "@type": "Recipe",
        "name": revision.title,
        "recipeYield": str(revision.servings),
        "recipeIngredient": [
            f"{name}, {number(quantity, comma=False)} {unit}" if quantity else f"{name}, по вкусу"
            for name, quantity, unit in lines
        ],
        "recipeInstructions": [{"@type": "HowToStep", "text": s.text} for s in revision.steps],
    }
    if revision.description:
        data["description"] = revision.description
    if images:
        data["image"] = images
    if cuisine:
        data["recipeCuisine"] = cuisine
    if dish_type:
        data["recipeCategory"] = dish_type
    if prep := _minutes(revision.active_minutes):
        data["prepTime"] = prep
    if total := _minutes(revision.total_minutes):
        data["totalTime"] = total
    if not stored.missing and stored.total.kcal > 0:
        serving = stored.per_serving(revision.servings)
        data["nutrition"] = {
            "@type": "NutritionInformation",
            "servingSize": "1 порция",
            "calories": f"{number(serving.kcal, comma=False)} kcal",
            "proteinContent": f"{number(serving.protein, comma=False)} g",
            "fatContent": f"{number(serving.fat, comma=False)} g",
            "carbohydrateContent": f"{number(serving.carbs, comma=False)} g",
        }
    # "<" cannot close the script tag when it is written as an escape.
    return json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")


async def _variants(
    db: AsyncSession, revision: RecipeRevision, names: dict[int, str]
) -> list[VariantView]:
    """Variants that are offered, with what is replaced in each; only confirmed replacements."""
    if not revision.variants:
        return []
    subs = list(
        await db.scalars(
            select(Substitution)
            .where(Substitution.revision_id == revision.id, Substitution.status == variants.ACTIVE)
            .order_by(Substitution.id)
        )
    )
    wanted = {s.ingredient_id for s in subs if s.ingredient_id}
    replaced = (
        dict(
            (
                await db.execute(
                    select(Ingredient.id, Ingredient.name).where(Ingredient.id.in_(wanted))
                )
            ).all()
        )
        if wanted
        else {}
    )
    by_key = {line.line_key: names[line.ingredient_id] for line in revision.ingredients}
    found = []
    for kind, values in revision.variants.items():
        total = Facts(*(Decimal(str(values[key])) for key in ("kcal", "protein", "fat", "carbs")))
        changes = []
        for sub in subs:
            if sub.kind != kind or sub.line_key not in by_key:
                continue
            old = by_key[sub.line_key]
            text = (
                f"вместо «{old}» — «{replaced[sub.ingredient_id]}»"
                if sub.ingredient_id
                else f"без «{old}»"
            )
            changes.append(text)
        missing = values.get("missing")
        found.append(
            VariantView(
                variants.KINDS[kind],
                changes,
                total.times(Decimal(1) / revision.servings).rounded(),
                tuple(str(x) for x in missing) if isinstance(missing, list) else (),
            )
        )
    return found


@dataclass(frozen=True)
class Front:
    """What is read before the page itself: its cache key, who may see it, who wrote it."""

    key: str
    visibility: str
    author: User | None


async def stamp(db: AsyncSession, slug: str) -> Front | None:
    """The identity and versions of a public page, in one query; None if there is no page."""
    directory = select(CacheVersion.version).where(CacheVersion.id == DIRECTORY).scalar_subquery()
    row = (
        await db.execute(
            select(Recipe.id, Recipe.page_version, directory, Recipe.visibility, User)
            .outerjoin(User, User.id == Recipe.author_id)
            .where(
                Recipe.slug == slug,
                Recipe.hidden.is_(False),
                Recipe.published_revision_id.is_not(None),
            )
        )
    ).first()
    if row is None:
        return None
    return Front(f"{row[0]}.{row[1]}.{row[2]}", row[3], row[4])


async def load(
    db: AsyncSession, slug: str, storage: Storage, servings: int | None = None
) -> Page | None:
    """What a guest sees: the published revision of a visible recipe, nothing else."""
    recipe = await db.scalar(
        select(Recipe).where(
            Recipe.slug == slug,
            Recipe.hidden.is_(False),
            Recipe.published_revision_id.is_not(None),
        )
    )
    if recipe is None or recipe.published_revision_id is None:
        return None
    revision = await service.load_revision(db, recipe.published_revision_id)
    if revision is None:
        return None
    return await build(db, revision, storage, servings)


async def build(
    db: AsyncSession, revision: RecipeRevision, storage: Storage, servings: int | None = None
) -> Page:
    """The page of any revision; the caller decides who may see it."""
    names = dict(
        (await db.execute(select(Ingredient.id, Ingredient.name).where(
            Ingredient.id.in_([line.ingredient_id for line in revision.ingredients])
        ))).all()
    )  # fmt: skip
    units = {unit.id: unit.name for unit in await db.scalars(select(Unit))}

    options = await service.choices(db)
    cuisine = options.name_of("cuisine", revision.cuisine_id)
    dish_type = options.name_of("dish_type", revision.dish_type_id)
    gallery = [
        PagePhoto(
            photos.url(storage, p.key, "m"), photos.url(storage, p.key, "l"), p.width, p.height
        )
        for p in revision.photos
    ]
    wanted = servings if servings and 1 <= servings <= service.MAX_SERVINGS else revision.servings
    factor = Decimal(wanted) / revision.servings
    stored = _stored(revision)
    lines = []
    plain: list[tuple[str, Decimal | None, str]] = []
    for line in revision.ingredients:
        unit = units.get(line.unit_id, "") if line.unit_id else ""
        name = names[line.ingredient_id]
        plain.append((name, line.quantity, unit))
        scaled = line.quantity * factor if line.quantity is not None else None
        grams = line.grams * factor if line.grams is not None else None
        lines.append(
            PageLine(
                name=name,
                quantity=number(scaled) if scaled is not None else "",
                unit=unit,
                grams=number(grams) if grams is not None and unit != "г" else "",
                group=line.group_name,
                optional=line.optional,
                to_taste=line.quantity is None,
            )
        )
    return Page(
        recipe_id=revision.recipe_id,
        revision_id=revision.id,
        dish_type_id=revision.dish_type_id,
        complete=bool(
            await db.scalar(
                # Only constants are interpolated.
                text(f"SELECT {COMPLETE} FROM recipe_revision rr WHERE rr.id = :id"),  # noqa: S608
                {"id": revision.id},
            )
        ),
        title=revision.title,
        description=revision.description,
        cuisine=cuisine,
        dish_type=dish_type,
        difficulty=service.DIFFICULTIES.get(revision.difficulty or "", ""),
        servings=wanted,
        base_servings=revision.servings,
        active_minutes=revision.active_minutes,
        total_minutes=revision.total_minutes,
        lines=lines,
        steps=[
            PageStep(
                s.text,
                s.timer_seconds // 60 if s.timer_seconds else None,
                photos.url(storage, s.photo_key, "m") if s.photo_key else None,
                photos.url(storage, s.photo_key, "l") if s.photo_key else None,
            )
            for s in revision.steps
        ],
        photos=gallery,
        per_serving=stored.per_serving(revision.servings),
        per_100g=stored.per_100g(),
        whole=stored.total.times(factor).rounded(),
        missing=stored.missing,
        markup=_markup(revision, plain, stored, cuisine, dish_type, [p.large for p in gallery]),
        sporty=revision.sporty,
        tags=_tags(
            (options.code_of("dish_type", revision.dish_type_id), dish_type),
            (options.code_of("cuisine", revision.cuisine_id), cuisine),
            (
                revision.difficulty or "",
                service.DIFFICULTIES.get(revision.difficulty or "", ""),
            ),
        ),
        variants=await _variants(db, revision, names),
    )
