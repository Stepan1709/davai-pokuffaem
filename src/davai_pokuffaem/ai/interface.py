"""The interface of the language model; answers are checked by a schema."""

from dataclasses import dataclass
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


@dataclass(frozen=True)
class RecipeText:
    """The words of a recipe by field: title, description, step_1, step_2, ..."""

    fields: dict[str, str]


class Unavailable(Exception):  # noqa: N818 - reads as a state, not an error
    """The model is switched off, not connected or did not answer."""


class Moderator(Protocol):
    enabled: bool

    async def moderate(self, text: RecipeText) -> Moderation: ...
