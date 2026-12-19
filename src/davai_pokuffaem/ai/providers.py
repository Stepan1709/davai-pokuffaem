"""The providers: switched off, and a fake one for tests. A real one comes later."""

import re
from decimal import Decimal
from typing import ClassVar

from davai_pokuffaem.ai.interface import (
    CardDraft,
    CardLine,
    Model,
    Moderation,
    RecipeText,
    Reply,
    SubstitutionRequest,
    Suggestion,
    Suggestions,
    Typo,
    Unavailable,
    Usage,
)

PROVIDERS = ("disabled", "fake")


class Disabled:
    """Nothing is connected; every recipe goes to a person."""

    name = "disabled"
    enabled = False

    async def moderate(self, text: RecipeText) -> Reply[Moderation]:
        raise Unavailable

    async def make_substitutions(self, request: SubstitutionRequest) -> Reply[Suggestions]:
        raise Unavailable

    async def draft_card(self, title: str, notes: str) -> Reply[CardDraft]:
        raise Unavailable


def _reply[T](answer: T) -> Reply[T]:
    return Reply(answer, Usage("fake-1", 100, 20, Decimal("0.01")))


class Fake:
    """Follows markers in the text, so that tests can steer the answer."""

    name = "fake"
    enabled = True
    MISSPELLED: ClassVar[dict[str, str]] = {"малако": "молоко", "сахор": "сахар"}
    REPLACEMENTS: ClassVar[dict[str, str]] = {
        "Грецкий орех": "Семечки",
        "Молоко": "Овсяное молоко",
    }

    async def moderate(self, text: RecipeText) -> Reply[Moderation]:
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
        return _reply(Moderation(verdict=verdict, typos=typos))

    async def make_substitutions(self, request: SubstitutionRequest) -> Reply[Suggestions]:
        def product(name: str) -> str | None:
            if "ИИ:замены" in request.title:
                return self.REPLACEMENTS.get(name)
            if "ИИ:запрещённая" in request.title:
                return name
            if "ИИ:новый" in request.title:
                return "Тыквенные семечки"
            return None

        items = [
            Suggestion(line=need.line, kind=kind, product=found, grams=need.grams)
            for need in request.lines
            if (found := product(need.name)) is not None
            for kind in need.kinds
        ]
        return _reply(Suggestions(items=items))

    async def draft_card(self, title: str, notes: str) -> Reply[CardDraft]:
        names = [part.strip() for part in notes.split(",") if part.strip()]
        return _reply(
            CardDraft(
                description=f"Черновик: {title}.",
                servings=4,
                lines=[CardLine(name=name, grams=Decimal(100)) for name in names],
                steps=["Приготовить и проверить этот шаг."],
            )
        )


def build(provider: str) -> Model:
    if provider == "disabled":
        return Disabled()
    if provider == "fake":
        return Fake()
    raise ValueError(f"unknown provider: {provider}")
