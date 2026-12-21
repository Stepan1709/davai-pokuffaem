"""The providers: switched off, and a fake one for tests. A real one comes later."""

from decimal import Decimal

from davai_pokuffaem.ai.interface import (
    CardDraft,
    CardLine,
    Model,
    Reply,
    Unavailable,
    Usage,
)

PROVIDERS = ("disabled", "fake")


class Disabled:
    """Nothing is connected: editors get no drafts."""

    name = "disabled"
    enabled = False

    async def draft_card(self, title: str, notes: str) -> Reply[CardDraft]:
        raise Unavailable


def _reply[T](answer: T) -> Reply[T]:
    return Reply(answer, Usage("fake-1", 100, 20, Decimal("0.01")))


class Fake:
    """Follows markers in the text, so that tests can steer the answer."""

    name = "fake"
    enabled = True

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
