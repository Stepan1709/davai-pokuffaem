"""Nicknames: what they may look like, and a free one made from an address or a name."""

import re
import secrets

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.models import User

FORM = re.compile(r"[a-z][a-z0-9_]{2,29}")
RULES = "Ник: от 3 до 30 латинских букв, цифр и «_», начинается с буквы."
# Names that would look like the site speaking.
RESERVED = frozenset(
    {
        "admin",
        "administrator",
        "moderator",
        "support",
        "help",
        "root",
        "system",
        "davai",
        "pokuffaem",
        "official",
        "settings",
        "people",
        "feed",
        "api",
        "null",
        "undefined",
    }
)
# Russian letters spelled in Latin ones, for names typed in Russian.
_LATIN = dict(
    zip(
        "абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
        [
            "a",
            "b",
            "v",
            "g",
            "d",
            "e",
            "e",
            "zh",
            "z",
            "i",
            "y",
            "k",
            "l",
            "m",
            "n",
            "o",
            "p",
            "r",
            "s",
            "t",
            "u",
            "f",
            "kh",
            "ts",
            "ch",
            "sh",
            "shch",
            "",
            "y",
            "",
            "e",
            "yu",
            "ya",
        ],
        strict=True,
    )
)


class HandleError(Exception):
    """The nickname cannot be taken; the message is for the person."""


def normalize(handle: str) -> str:
    return handle.strip().lstrip("@").lower()


def check(handle: str) -> str:
    """The nickname as it is stored, or HandleError."""
    handle = normalize(handle)
    if not FORM.fullmatch(handle):
        raise HandleError(RULES)
    if handle in RESERVED:
        raise HandleError("Этот ник занят, выберите другой.")
    return handle


async def taken(db: AsyncSession, handle: str, other_than: int | None = None) -> bool:
    query = select(User.id).where(func.lower(User.handle) == handle.lower())
    if other_than is not None:
        query = query.where(User.id != other_than)
    return await db.scalar(query) is not None


def _seed(text: str) -> str:
    latin = "".join(_LATIN.get(ch, ch) for ch in text.lower())
    cleaned = re.sub(r"[^a-z0-9_]", "", latin)[:20]
    if not cleaned[:1].isalpha() or len(cleaned) < 3:
        cleaned = "cook" + cleaned[:16]
    return cleaned


async def free(db: AsyncSession, seed: str) -> str:
    """A free nickname close to the seed: the part of an address before "@", or a name."""
    base = _seed(seed.partition("@")[0])
    candidate = base
    for _ in range(20):
        if candidate not in RESERVED and not await taken(db, candidate):
            return candidate
        candidate = f"{base}{secrets.randbelow(10_000)}"
    return f"cook{secrets.token_hex(6)}"
