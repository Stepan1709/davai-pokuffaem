import pytest

from davai_pokuffaem.moderation import filters


def problems(**fields: str) -> list[str]:
    return [f"{p.where}: {p.reason}" for p in filters.check(fields)]


@pytest.mark.parametrize(
    "text",
    [
        "Рецепт на http://example.com/best",
        "Смотрите https://t.me/channel",
        "Больше на www.recipes.ru",
        "Заходите на supersite.com за добавкой",
        "Пишите в t.me/chef",
    ],
)
def test_links_are_found(text: str) -> None:
    [found] = problems(description=text)

    assert found.startswith("Описание") and "ссылк" in found


@pytest.mark.parametrize(
    "text",
    [
        "Добавьте 200 г муки.2 ст. л. сахара.",
        "Варить 1.5 часа при 180 градусах.",
        "Подавать горячим. Хлеб, небо, педикюр, сукно, бляшка.",
        "Соль.Перец.Масло",
    ],
)
def test_ordinary_cooking_text_passes(text: str) -> None:
    assert problems(description=text, step_1=text) == []


@pytest.mark.parametrize("text", ["Это говно", "полное ГОВНО!", "г о в н о", "ГoВнО", "блядь"])
def test_profanity_is_found_even_when_disguised(text: str) -> None:
    [found] = problems(title=text)

    assert found.startswith("Название") and "нецензур" in found


@pytest.mark.parametrize(
    "text",
    [
        "Покупайте!!!!!!!!!!!!",
        "ааааааааааааааа",
        "вкусно вкусно вкусно вкусно вкусно вкусно",
        "ОЧЕНЬ ВКУСНЫЙ РЕЦЕПТ ТОЛЬКО У НАС ЗАХОДИТЕ",
        "Звоните +7 (916) 123-45-67 и заказывайте",
        "Пишите на chef@example.com",
    ],
)
def test_spam_is_found(text: str) -> None:
    [found] = problems(description=text)

    assert "спам" in found


def test_short_capitals_and_repeated_ingredients_are_not_spam() -> None:
    assert problems(title="ОК", description="Соль, соль, перец. Подавать с хлебом.") == []


def test_every_field_is_named_once() -> None:
    found = problems(title="http://a.ru", step_2="http://b.ru", step_3="ok")

    assert found[0].startswith("Название") and found[1].startswith("Шаг 2") and len(found) == 2
