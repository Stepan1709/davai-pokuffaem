"""The questionnaire: saved only with a consent, deleted together with it."""

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import func

from davai_pokuffaem.accounts.models import Consent
from davai_pokuffaem.accounts.service import POLICY_VERSION
from davai_pokuffaem.ingredients import service as products
from davai_pokuffaem.ingredients.models import Ingredient, Tag
from davai_pokuffaem.profiles.models import Diet, DietaryExclusion, DietBan, HealthProfile

HEALTH_CONSENT = "health_data"
GOALS = {
    "maintain": "поддерживать вес",
    "gain": "набрать массу",
    "lose": "похудеть",
    "enjoy": "вкусно есть",
}
ALLERGY = "allergy"
DISLIKE = "dislike"
MAX_DISLIKES = 50
MAX_TARGET = 20_000


class ProfileError(Exception):
    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__(errors)
        self.errors = errors


@dataclass
class ProfileData:
    goal: str = ""
    diet: str = ""
    kcal: str = ""
    protein: str = ""
    fat: str = ""
    carbs: str = ""
    allergies: list[str] = field(default_factory=list)
    # One product name per line.
    dislikes: str = ""
    consent: bool = False


@dataclass(frozen=True)
class Exclusions:
    """What does not suit the user, with the words to say why."""

    # tag code -> reason shown to the user
    tags: dict[str, str]
    # product id -> product name
    products: dict[int, str]

    def __bool__(self) -> bool:
        return bool(self.tags or self.products)


async def has_consent(db: AsyncSession, user_id: int) -> bool:
    return (
        await db.scalar(
            select(Consent.id).where(
                Consent.user_id == user_id,
                Consent.kind == HEALTH_CONSENT,
                Consent.revoked_at.is_(None),
            )
        )
        is not None
    )


def _target(text: str, errors: dict[str, str], key: str, label: str) -> int | None:
    text = text.strip()
    if not text:
        return None
    try:
        value = Decimal(text.replace(",", "."))
    except InvalidOperation:
        value = Decimal(-1)
    if not value.is_finite() or value != value.to_integral_value() or not 0 < value <= MAX_TARGET:
        errors[key] = f"{label}: целое число больше нуля."
        return None
    return int(value)


async def save(db: AsyncSession, user_id: int, data: ProfileData) -> None:
    """Without a consent nothing is stored: the consent is given with the first save."""
    errors: dict[str, str] = {}
    consented = await has_consent(db, user_id)
    if not consented and not data.consent:
        errors["consent"] = "Нужно отдельное согласие на обработку данных о здоровье."
    if data.goal and data.goal not in GOALS:
        errors["goal"] = "Выберите цель из списка."
    diets = set(await db.scalars(select(Diet.code)))
    if data.diet and data.diet not in diets:
        errors["diet"] = "Выберите тип питания из списка."
    allergens = {
        code: tag_id
        for tag_id, code in await db.execute(select(Tag.id, Tag.code).where(Tag.kind == "allergen"))
    }
    if any(code not in allergens for code in data.allergies):
        errors["allergies"] = "Выберите аллергены из списка."
    targets = {
        key: _target(getattr(data, key), errors, key, label)
        for key, label in (
            ("kcal", "Калории"),
            ("protein", "Белки"),
            ("fat", "Жиры"),
            ("carbs", "Углеводы"),
        )
    }
    disliked: dict[int, str] = {}
    for line in data.dislikes.splitlines():
        if not line.strip():
            continue
        found = await products.find(db, line, user_id)
        if found is None:
            errors["dislikes"] = f"Продукт «{line.strip()[:60]}» не найден в справочнике."
            break
        disliked[found.id] = found.name
    if len(disliked) > MAX_DISLIKES:
        errors["dislikes"] = f"Не больше {MAX_DISLIKES} продуктов."
    if errors:
        raise ProfileError(errors)

    if not consented:
        db.add(Consent(user_id=user_id, kind=HEALTH_CONSENT, version=POLICY_VERSION))
    profile = await db.get(HealthProfile, user_id) or HealthProfile(user_id=user_id)
    profile.goal = data.goal or None
    profile.diet = data.diet or None
    for key, value in targets.items():
        setattr(profile, key, value)
    db.add(profile)
    await db.execute(delete(DietaryExclusion).where(DietaryExclusion.user_id == user_id))
    await db.flush()
    for code in dict.fromkeys(data.allergies):
        db.add(
            DietaryExclusion(user_id=user_id, tag_id=allergens[code], reason=ALLERGY),
        )
    for ingredient_id in disliked:
        db.add(DietaryExclusion(user_id=user_id, ingredient_id=ingredient_id, reason=DISLIKE))
    await db.commit()


async def revoke(db: AsyncSession, user_id: int) -> None:
    """Withdrawing the consent deletes the questionnaire and switches the warnings off."""
    await db.execute(delete(DietaryExclusion).where(DietaryExclusion.user_id == user_id))
    await db.execute(delete(HealthProfile).where(HealthProfile.user_id == user_id))
    await db.execute(
        update(Consent)
        .where(
            Consent.user_id == user_id,
            Consent.kind == HEALTH_CONSENT,
            Consent.revoked_at.is_(None),
        )
        .values(revoked_at=func.now())
    )
    await db.commit()


async def as_data(db: AsyncSession, user_id: int) -> ProfileData:
    profile = await db.get(HealthProfile, user_id)
    if profile is None or not await has_consent(db, user_id):
        return ProfileData()
    tag_codes = [
        code
        for (code,) in await db.execute(
            select(Tag.code)
            .join(DietaryExclusion, DietaryExclusion.tag_id == Tag.id)
            .where(DietaryExclusion.user_id == user_id)
            .order_by(Tag.code)
        )
    ]
    names = [
        name
        for (name,) in await db.execute(
            select(Ingredient.name)
            .join(DietaryExclusion, DietaryExclusion.ingredient_id == Ingredient.id)
            .where(DietaryExclusion.user_id == user_id)
            .order_by(Ingredient.name)
        )
    ]
    return ProfileData(
        goal=profile.goal or "",
        diet=profile.diet or "",
        kcal=str(profile.kcal or ""),
        protein=str(profile.protein or ""),
        fat=str(profile.fat or ""),
        carbs=str(profile.carbs or ""),
        allergies=tag_codes,
        dislikes="\n".join(names),
        consent=True,
    )


async def allergens(db: AsyncSession) -> dict[str, str]:
    rows = await db.execute(
        select(Tag.code, Tag.name).where(Tag.kind == "allergen").order_by(Tag.name)
    )
    return {code: name for code, name in rows}


async def diets(db: AsyncSession) -> dict[str, str]:
    return {code: name for code, name in await db.execute(select(Diet.code, Diet.name))}


async def exclusions(db: AsyncSession, user_id: int | None) -> Exclusions | None:
    """What does not suit the user; None without a consent or a questionnaire."""
    if user_id is None or not await has_consent(db, user_id):
        return None
    profile = await db.get(HealthProfile, user_id)
    if profile is None:
        return None
    tags: dict[str, str] = {}
    if profile.diet:
        diet_name = await db.scalar(select(Diet.name).where(Diet.code == profile.diet))
        for (code,) in await db.execute(
            select(Tag.code)
            .join(DietBan, DietBan.tag_id == Tag.id)
            .where(DietBan.diet_code == profile.diet)
        ):
            tags[code] = f"не подходит под тип питания «{diet_name}»"
    for code, name in await db.execute(
        select(Tag.code, Tag.name)
        .join(DietaryExclusion, DietaryExclusion.tag_id == Tag.id)
        .where(DietaryExclusion.user_id == user_id)
    ):
        # An allergy is the stronger reason, it replaces the diet one.
        tags[code] = f"аллерген «{name}»"
    disliked = {
        i: name
        for i, name in await db.execute(
            select(Ingredient.id, Ingredient.name)
            .join(DietaryExclusion, DietaryExclusion.ingredient_id == Ingredient.id)
            .where(DietaryExclusion.user_id == user_id)
        )
    }
    return Exclusions(tags, disliked)
