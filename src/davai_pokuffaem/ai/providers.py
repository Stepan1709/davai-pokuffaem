"""The providers: switched off, and a fake one for tests. A real one comes later."""

import re
from typing import ClassVar

from davai_pokuffaem.ai.interface import Moderation, Moderator, RecipeText, Typo, Unavailable

PROVIDERS = ("disabled", "fake")


class Disabled:
    """Nothing is connected; every recipe goes to a person."""

    enabled = False

    async def moderate(self, text: RecipeText) -> Moderation:
        raise Unavailable


class Fake:
    """Follows markers in the text, so that tests can steer the answer."""

    enabled = True
    MISSPELLED: ClassVar[dict[str, str]] = {"малако": "молоко", "сахор": "сахар"}

    async def moderate(self, text: RecipeText) -> Moderation:
        everything = " ".join(text.fields.values())
        if "ИИ:сбой" in everything:
            raise Unavailable
        verdict = "clean"
        if "ИИ:сомнительно" in everything:
            verdict = "doubtful"
        if "ИИ:отклонено" in everything:
            verdict = "rejected"
        typos = [
            Typo(field=field, word=word, suggestion=right)
            for field, value in text.fields.items()
            for word, right in self.MISSPELLED.items()
            if re.search(rf"\b{word}\b", value.lower())
        ]
        return Moderation(verdict=verdict, typos=typos)


def build(provider: str) -> Moderator:
    if provider == "disabled":
        return Disabled()
    if provider == "fake":
        return Fake()
    raise ValueError(f"unknown provider: {provider}")
