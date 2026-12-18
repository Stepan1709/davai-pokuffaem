"""The words of a revision as one text per field, and misprints found in them."""

import re

from davai_pokuffaem.recipes.models import RecipeRevision

FIELD = re.compile(r"title|description|step_[1-9][0-9]*")


def texts(revision: RecipeRevision) -> dict[str, str]:
    """Title, description, steps (counted from 1) and ingredient groups."""
    found = {"title": revision.title, "description": revision.description}
    for number, step in enumerate(revision.steps, start=1):
        found[f"step_{number}"] = step.text
    groups = dict.fromkeys(line.group_name for line in revision.ingredients if line.group_name)
    for number, group in enumerate(groups, start=1):
        found[f"group_{number}"] = group
    return found


def trusted(fields: dict[str, str], found: list[dict[str, str]]) -> list[dict[str, str]]:
    """Keep what really stands in the text: the model's answer is not taken on faith."""
    kept = []
    for typo in found:
        field, word = typo.get("field", ""), typo.get("word", "")
        if FIELD.fullmatch(field) and word and word in fields.get(field, ""):
            kept.append({"field": field, "word": word, "suggestion": typo.get("suggestion", "")})
    return kept
