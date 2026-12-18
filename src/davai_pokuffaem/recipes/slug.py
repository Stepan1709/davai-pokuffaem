"""Latin addresses from Russian titles."""

import re

LETTERS = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "zh",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu",
    "я": "ya",
}  # fmt: skip
MAX_LENGTH = 60
PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def make_slug(title: str) -> str:
    latin = "".join(LETTERS.get(char, char) for char in title.casefold())
    words = re.sub(r"[^a-z0-9]+", "-", latin).strip("-")
    return words[:MAX_LENGTH].strip("-") or "recipe"
