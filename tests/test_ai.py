import asyncio

import pytest

from davai_pokuffaem.ai import interface, providers


def moderate(provider: interface.Model, **fields: str) -> interface.Moderation:
    return asyncio.run(provider.moderate(interface.RecipeText(fields))).answer


def test_disabled_provider_is_off_and_says_so() -> None:
    provider = providers.build("disabled")

    assert provider.enabled is False
    with pytest.raises(interface.Unavailable):
        moderate(provider, title="Суп")


def test_fake_provider_calls_a_plain_recipe_clean() -> None:
    result = moderate(providers.build("fake"), title="Суп", description="Простой суп.")

    assert result.verdict == "clean" and result.typos == []


@pytest.mark.parametrize(
    ("marker", "verdict"), [("ИИ:сомнительно", "doubtful"), ("ИИ:отклонено", "rejected")]
)
def test_fake_provider_follows_markers(marker: str, verdict: str) -> None:
    assert moderate(providers.build("fake"), description=f"Суп {marker}").verdict == verdict


def test_fake_provider_can_fail() -> None:
    with pytest.raises(interface.Unavailable):
        moderate(providers.build("fake"), description="ИИ:сбой")


def test_fake_provider_names_the_field_of_a_typo() -> None:
    result = moderate(providers.build("fake"), title="Суп", step_2="Добавить малако.")

    [typo] = result.typos
    assert (typo.field, typo.word, typo.suggestion) == ("step_2", "малако", "молоко")


def test_unknown_provider_is_refused() -> None:
    with pytest.raises(ValueError, match="provider"):
        providers.build("gpt")


def test_answer_is_checked_by_the_schema() -> None:
    with pytest.raises(ValueError, match="verdict"):
        interface.Moderation.model_validate({"verdict": "maybe"})
    with pytest.raises(ValueError, match="word"):
        interface.Moderation.model_validate(
            {"verdict": "clean", "typos": [{"field": "title", "word": "", "suggestion": "x"}]}
        )
