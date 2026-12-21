"""The context of a page as plain JSON values.

The site draws pages itself and asks the API for what a template used to be given: the
same data, without the parts that only make sense inside a template (functions, requests).
"""

import dataclasses
from collections.abc import Callable, Iterable, Mapping
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from pydantic import BaseModel
from sqlalchemy import Row
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm.exc import UnmappedInstanceError

_DROP: Any = object()


def _model_columns(value: object) -> dict[str, Any] | None:
    """Columns of a database row; relations are left out, they are not loaded."""
    try:
        mapper = sa_inspect(value).mapper
    except UnmappedInstanceError, AttributeError, Exception:
        return None
    return {attribute.key: getattr(value, attribute.key) for attribute in mapper.column_attrs}


def _value(value: object, drop: tuple[str, ...]) -> Any:
    if value is None or isinstance(value, bool | int | str):
        return value
    if isinstance(value, float):
        return value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, Enum):
        return _value(value.value, drop)
    if isinstance(value, Callable):  # type: ignore[arg-type]
        return _DROP
    if isinstance(value, BaseModel):
        return _value(value.model_dump(), drop)
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: shown
            for field in dataclasses.fields(value)
            if (shown := _value(getattr(value, field.name), drop)) is not _DROP
        }
    if isinstance(value, Mapping):
        found = {}
        for key, item in value.items():
            if str(key) in drop:
                continue
            if (shown := _value(item, drop)) is not _DROP:
                found[str(key)] = shown
        return found
    if isinstance(value, set | frozenset):
        items: Iterable[object] = sorted(value, key=str)
        return [shown for item in items if (shown := _value(item, drop)) is not _DROP]
    if isinstance(value, list | tuple | Row):
        return [shown for item in value if (shown := _value(item, drop)) is not _DROP]
    if (columns := _model_columns(value)) is not None:
        return _value(columns, drop)
    return _DROP


def plain(value: object, drop: tuple[str, ...] = ()) -> Any:
    """JSON values of `value`; keys named in `drop` are removed at every level."""
    shown = _value(value, drop)
    return None if shown is _DROP else shown
