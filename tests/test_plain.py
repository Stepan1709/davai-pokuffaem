"""The data of a page as JSON: what the site gets instead of a rendered template."""

import datetime
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum

from davai_pokuffaem.web.plain import plain


class Color(Enum):
    RED = "red"


@dataclass
class Row:
    name: str
    amount: Decimal
    when: datetime.date


def test_plain_values_pass_and_containers_are_walked() -> None:
    value = {"a": 1, "b": [1, (2, 3)], "c": {"d": None, "e": True}}

    assert plain(value) == {"a": 1, "b": [1, [2, 3]], "c": {"d": None, "e": True}}


def test_dataclasses_dates_decimals_enums_and_sets_become_json_values() -> None:
    row = Row("Суп", Decimal("1.50"), datetime.date(2026, 12, 21))

    assert plain(row) == {"name": "Суп", "amount": 1.5, "when": "2026-12-21"}
    assert plain(datetime.datetime(2026, 12, 21, 10, 5, tzinfo=datetime.UTC)) == (
        "2026-12-21T10:05:00+00:00"
    )
    assert plain(Color.RED) == "red"
    assert plain({3, 1, 2}) == [1, 2, 3]


def test_keys_become_strings_and_what_cannot_be_shown_is_left_out() -> None:
    value = {1: "a", "f": lambda: 1, "keep": 0, "obj": object()}

    assert plain(value) == {"1": "a", "keep": 0}


def test_the_request_and_the_session_are_not_part_of_the_page() -> None:
    class Anything:
        pass

    value = {"request": Anything(), "session": Anything(), "x": 1}
    shown = plain(value, drop=("request", "session"))

    assert shown == {"x": 1}
