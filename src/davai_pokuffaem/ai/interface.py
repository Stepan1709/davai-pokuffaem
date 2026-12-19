"""The interface of the language model; answers are checked by a schema."""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal, Protocol

from pydantic import BaseModel, Field


class Typo(BaseModel):
    # "title", "description" or "step_<n>".
    field: str = Field(max_length=20)
    word: str = Field(min_length=1, max_length=60)
    suggestion: str = Field(min_length=1, max_length=60)


class Moderation(BaseModel):
    verdict: Literal["clean", "doubtful", "rejected"]
    typos: list[Typo] = Field(default_factory=list, max_length=20)


class Suggestion(BaseModel):
    """What to put instead of one line for one kind of variant."""

    line: int = Field(ge=0)
    kind: str = Field(max_length=16)
    # None: the line can simply be left out.
    product: str | None = Field(default=None, max_length=100)
    grams: Decimal | None = Field(default=None, gt=0, le=100_000)


class Suggestions(BaseModel):
    items: list[Suggestion] = Field(default_factory=list, max_length=100)


class CardLine(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    grams: Decimal | None = Field(default=None, gt=0, le=100_000)


class CardDraft(BaseModel):
    description: str = Field(max_length=2000)
    servings: int = Field(ge=1, le=100)
    lines: list[CardLine] = Field(max_length=50)
    steps: list[str] = Field(max_length=30)


@dataclass(frozen=True)
class RecipeText:
    """The words of a recipe by field: title, description, step_1, step_2, ..."""

    fields: dict[str, str]


@dataclass(frozen=True)
class Need:
    """A line that breaks the rules of some kinds of variant."""

    line: int
    name: str
    grams: Decimal | None
    kinds: list[str]


@dataclass(frozen=True)
class SubstitutionRequest:
    title: str
    lines: list[Need]
    # For each kind, the tags a replacement must not have.
    banned: dict[str, list[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class Usage:
    prompt_version: str
    tokens_in: int
    tokens_out: int
    cost_rub: Decimal


@dataclass(frozen=True)
class Reply[T]:
    answer: T
    usage: Usage


class Unavailable(Exception):  # noqa: N818 - reads as a state, not an error
    """The model is switched off, not connected or did not answer."""


class Model(Protocol):
    # The name written into the journal of calls.
    name: str
    enabled: bool

    async def moderate(self, text: RecipeText) -> Reply[Moderation]: ...

    async def make_substitutions(self, request: SubstitutionRequest) -> Reply[Suggestions]: ...

    async def draft_card(self, title: str, notes: str) -> Reply[CardDraft]: ...
