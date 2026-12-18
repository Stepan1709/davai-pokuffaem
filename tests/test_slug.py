import pytest

from davai_pokuffaem.recipes.slug import make_slug


@pytest.mark.parametrize(
    ("title", "slug"),
    [
        ("Борщ с говядиной", "borshch-s-govyadinoy"),
        ("  Щи -- «кислые»!  ", "shchi-kislye"),
        ("Pancakes 2.0", "pancakes-2-0"),
        ("Ёжики в томате", "yozhiki-v-tomate"),
        ("!!!", "recipe"),
        ("", "recipe"),
        ("я" * 300, "ya" * 30),
    ],
)
def test_title_becomes_a_latin_address(title: str, slug: str) -> None:
    assert make_slug(title) == slug
