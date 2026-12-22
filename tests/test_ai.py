import asyncio

import pytest

from davai_pokuffaem.ai import interface, providers


def draft(provider: interface.Model, title: str, notes: str) -> interface.CardDraft:
    return asyncio.run(provider.draft_card(title, notes)).answer


def test_disabled_provider_is_off_and_says_so() -> None:
    provider = providers.build("disabled")

    assert provider.enabled is False
    with pytest.raises(interface.Unavailable):
        draft(provider, "Суп", "Вода")


def test_fake_provider_drafts_a_card_from_the_notes() -> None:
    card = draft(providers.build("fake"), "Суп", "Вода, Морковь")

    assert [line.name for line in card.lines] == ["Вода", "Морковь"]
    assert card.servings == 4 and card.steps


def test_unknown_provider_is_refused() -> None:
    with pytest.raises(ValueError, match="provider"):
        providers.build("gpt")


def test_answer_is_checked_by_the_schema() -> None:
    with pytest.raises(ValueError, match="servings"):
        interface.CardDraft.model_validate(
            {"description": "", "servings": 0, "lines": [], "steps": []}
        )
    with pytest.raises(ValueError, match="name"):
        interface.CardDraft.model_validate(
            {"description": "", "servings": 1, "lines": [{"name": ""}], "steps": []}
        )
