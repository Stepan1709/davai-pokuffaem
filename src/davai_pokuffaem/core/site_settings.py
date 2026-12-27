"""Settings an administrator changes without a deploy.

Defaults live here; the table holds only what was changed. Secrets and service
addresses do not belong here: they come from the environment.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import DateTime, String, func, select
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from davai_pokuffaem.core import audit
from davai_pokuffaem.core.db import Base

Value = int | str


class SiteSetting(Base):
    __tablename__ = "site_setting"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[int | str] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


@dataclass(frozen=True)
class Number:
    key: str
    label: str
    default: int
    minimum: int
    maximum: int

    def parse(self, text: str) -> int:
        error = ValueError(f"Нужно целое число от {self.minimum} до {self.maximum}.")
        try:
            value = int(text.strip())
        except ValueError:
            raise error from None
        if not self.minimum <= value <= self.maximum:
            raise error
        return value

    def accepts(self, value: object) -> bool:
        return isinstance(value, int) and self.minimum <= value <= self.maximum


@dataclass(frozen=True)
class Choice:
    key: str
    label: str
    default: str
    options: dict[str, str]

    def parse(self, text: str) -> str:
        if text not in self.options:
            raise ValueError("Выберите значение из списка.")
        return text

    def accepts(self, value: object) -> bool:
        return value in self.options


Setting = Number | Choice

REPORT_THRESHOLD_RECIPE = Number(
    "report_threshold_recipe", "Жалоб, после которых рецепт скрывается", 3, 1, 100
)
REPORT_THRESHOLD_POST = Number(
    "report_threshold_post", "Жалоб, после которых пост скрывается", 3, 1, 100
)
REPORT_THRESHOLD_COMMENT = Number(
    "report_threshold_comment", "Жалоб, после которых комментарий скрывается", 3, 1, 100
)
REPORT_THRESHOLD_PROFILE = Number(
    "report_threshold_profile", "Жалоб, после которых аватарка сбрасывается", 5, 1, 100
)
AI_DAILY_LIMIT = Number("ai_daily_limit_rub", "Расход на ИИ в сутки, ₽", 100, 0, 100_000)
SPORTY_MAX_KCAL = Number("sporty_max_kcal", "«Спортивный»: ккал на 100 г не больше", 200, 1, 900)
SPORTY_MAX_CARBS = Number("sporty_max_carbs", "«Спортивный»: углеводов г не больше", 15, 0, 100)
SPORTY_MIN_PROTEIN = Number("sporty_min_protein", "«Спортивный»: белка г не меньше", 10, 0, 100)
REGISTER_PER_ADDRESS = Number("register_ip_attempts", "Регистраций с адреса в час", 5, 1, 1000)
LOGIN_PER_ADDRESS = Number("login_ip_attempts", "Входов с адреса за 15 минут", 20, 1, 1000)
LOGIN_PER_EMAIL = Number("login_email_attempts", "Входов на почту за 15 минут", 5, 1, 100)
FORGOT_PER_ADDRESS = Number("forgot_ip_attempts", "Восстановлений с адреса в час", 5, 1, 1000)
FORGOT_PER_EMAIL = Number("forgot_email_attempts", "Восстановлений на почту в час", 3, 1, 100)
RESEND_PER_USER = Number("resend_attempts", "Повторов письма подтверждения в час", 3, 1, 100)
PROPOSALS_PER_USER = Number("proposal_attempts", "Предложений продуктов в час", 20, 1, 1000)
FEEDBACK_PER_ADDRESS = Number(
    "feedback_attempts", "Сообщений обратной связи с адреса в час", 5, 1, 1000
)
FEEDBACK_ASK_DAYS = Number(
    "feedback_ask_days", "Через сколько дней снова просить отзыв (0 — не просить)", 30, 0, 3650
)
INVITES_PER_USER = Number("invite_attempts", "Приглашений на доски в час", 60, 1, 1000)
INVITES_PER_PERSON = Number(
    "invite_person_attempts", "Приглашений на доски одному человеку в сутки", 3, 1, 100
)
RECIPES_PER_USER = Number("recipe_attempts", "Новых рецептов в час", 20, 1, 1000)
PHOTOS_PER_USER = Number("photo_attempts", "Загрузок фото к рецептам в час", 200, 1, 10000)
LIKES_PER_USER = Number("like_attempts", "Лайков и голосов на досках в час", 300, 1, 10000)
FOLLOWS_PER_USER = Number("follow_attempts", "Подписок в час", 100, 1, 10000)
COOKED_PER_USER = Number("cooked_attempts", "Отметок «Я приготовил» в час", 60, 1, 1000)
POSTS_PER_USER = Number("post_attempts", "Новых постов в час", 20, 1, 1000)
COMMENTS_PER_USER = Number("comment_attempts", "Комментариев в час", 60, 1, 1000)
AVATARS_PER_USER = Number("avatar_attempts", "Загрузок аватарки в час", 20, 1, 1000)

SETTINGS: tuple[Setting, ...] = (
    REPORT_THRESHOLD_RECIPE,
    REPORT_THRESHOLD_POST,
    REPORT_THRESHOLD_COMMENT,
    REPORT_THRESHOLD_PROFILE,
    AI_DAILY_LIMIT,
    SPORTY_MAX_KCAL,
    SPORTY_MAX_CARBS,
    SPORTY_MIN_PROTEIN,
    REGISTER_PER_ADDRESS,
    LOGIN_PER_ADDRESS,
    LOGIN_PER_EMAIL,
    FORGOT_PER_ADDRESS,
    FORGOT_PER_EMAIL,
    RESEND_PER_USER,
    PROPOSALS_PER_USER,
    INVITES_PER_USER,
    INVITES_PER_PERSON,
    RECIPES_PER_USER,
    PHOTOS_PER_USER,
    LIKES_PER_USER,
    FOLLOWS_PER_USER,
    COOKED_PER_USER,
    POSTS_PER_USER,
    COMMENTS_PER_USER,
    AVATARS_PER_USER,
    FEEDBACK_PER_ADDRESS,
    FEEDBACK_ASK_DAYS,
)


def _effective(setting: Setting, stored: object) -> Value:
    # A value saved before the bounds were narrowed falls back to the default.
    if setting.accepts(stored):
        assert isinstance(stored, int | str)  # noqa: S101 - narrows the type for mypy
        return stored
    return setting.default


async def get_number(db: AsyncSession, setting: Number) -> int:
    stored = await db.scalar(select(SiteSetting.value).where(SiteSetting.key == setting.key))
    value = _effective(setting, stored)
    assert isinstance(value, int)  # noqa: S101 - a Number only accepts integers
    return value


async def get_choice(db: AsyncSession, setting: Choice) -> str:
    stored = await db.scalar(select(SiteSetting.value).where(SiteSetting.key == setting.key))
    value = _effective(setting, stored)
    assert isinstance(value, str)  # noqa: S101 - a Choice only accepts strings
    return value


async def get_all(db: AsyncSession) -> dict[str, Value]:
    rows = await db.execute(select(SiteSetting.key, SiteSetting.value))
    stored: dict[str, object] = {row.key: row.value for row in rows}
    return {s.key: _effective(s, stored.get(s.key)) for s in SETTINGS}


async def save(db: AsyncSession, actor_id: int, values: dict[str, Value]) -> None:
    """Store the values that differ from the current ones and log each change."""
    current = await get_all(db)
    for key, value in values.items():
        if current[key] == value:
            continue
        statement = insert(SiteSetting).values(key=key, value=value)
        await db.execute(
            statement.on_conflict_do_update(
                index_elements=["key"], set_={"value": value, "updated_at": func.now()}
            )
        )
        audit.record(db, actor_id, "setting.changed", key, {"old": current[key], "new": value})
    await db.commit()
