"""Cheap checks that run before any model: links, obscene words, spam."""

import re
from dataclasses import dataclass

LINK = re.compile(
    r"(?:https?://|www\.|\bt\.me/)"
    r"|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:ru|com|net|org|info|biz|xyz|top|su|me|io)\b",
    re.IGNORECASE,
)
PHONE = re.compile(r"(?:\+7|\b8)[\s(-]*\d{3}[\s)-]*\d{3}[\s-]*\d{2}[\s-]*\d{2}\b")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
SAME_CHARACTER = re.compile(r"(.)\1{9,}", re.DOTALL)
SAME_WORD = re.compile(r"\b(\w+)(?:\W+\1\b){5,}", re.IGNORECASE)

# Latin letters that look like Russian ones.
LOOKALIKES = str.maketrans("abekmhopctyx", "авекмнорстух")
PREFIXES = "(?:за|на|по|вы|с|у|от|до|раз|рас|пере|при|об|под)?"
OBSCENE = re.compile(
    "|".join(
        (
            r"хуй|хуе|хуя|хую|хуи",
            r"пизд",
            rf"{PREFIXES}(?:ебат|ебан|ебал|ебну|ебет|ебут|ебуч|еблан|ебло)",
            r"бляд|блят",
            r"муда[кч]|мудил|мудозвон",
            r"пидор|пидар|пидр|педераст",
            r"залуп|шлюх|говн|дерьм",
            r"сук[аиеуо]й?$|сучк|сучар",
        )
    )
)
LABELS = {"title": "Название", "description": "Описание"}


@dataclass(frozen=True)
class Problem:
    where: str
    reason: str


def label(field: str) -> str:
    if field.startswith("step_"):
        return f"Шаг {field.removeprefix('step_')}"
    return LABELS.get(field, field)


def _words(text: str) -> list[str]:
    folded = text.lower().replace("ё", "е").translate(LOOKALIKES)
    words = re.findall(r"[а-я]+", folded)
    # Letters spread out with spaces: "г о в н о".
    spread = re.findall(r"(?:\b[а-я]\b[\s.,*_-]*){4,}", folded)
    return words + [re.sub(r"[^а-я]", "", chunk) for chunk in spread]


def _is_spam(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    shouting = len(letters) >= 20 and sum(c.isupper() for c in letters) / len(letters) > 0.7
    return bool(
        SAME_CHARACTER.search(text)
        or SAME_WORD.search(text)
        or PHONE.search(text)
        or EMAIL.search(text)
        or shouting
    )


def check(fields: dict[str, str]) -> list[Problem]:
    """One problem per field, the first one found."""
    problems = []
    for field, text in fields.items():
        if EMAIL.search(text):
            # An address looks like a link to a site; it is a contact, so it is spam.
            reason = "текст похож на спам"
        elif LINK.search(text):
            reason = "ссылки в тексте не допускаются"
        elif any(OBSCENE.search(word) for word in _words(text)):
            reason = "нецензурная лексика"
        elif _is_spam(text):
            reason = "текст похож на спам"
        else:
            continue
        problems.append(Problem(label(field), reason))
    return problems
