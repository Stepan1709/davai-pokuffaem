"""The interface of the language model; answers are checked by a schema."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from pydantic import BaseModel, Field


class CardLine(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    grams: Decimal | None = Field(default=None, gt=0, le=100_000)


class CardDraft(BaseModel):
    description: str = Field(max_length=2000)
    servings: int = Field(ge=1, le=100)
    lines: list[CardLine] = Field(max_length=50)
    steps: list[str] = Field(max_length=30)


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

    async def draft_card(self, title: str, notes: str) -> Reply[CardDraft]: ...
