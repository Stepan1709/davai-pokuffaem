"""Errors as JSON: the site shows them in its own way."""

import logging

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy.exc import DBAPIError
from starlette.exceptions import HTTPException

logger = logging.getLogger(__name__)

MESSAGES = {
    404: "Такой страницы нет.",
    405: "Так эту страницу открыть нельзя.",
    503: "Сервис временно недоступен. Попробуйте чуть позже.",
}


async def _http_error(request: Request, error: Exception) -> Response:
    assert isinstance(error, HTTPException)  # noqa: S101 - narrows the type for mypy
    message = MESSAGES.get(error.status_code, error.detail)
    return JSONResponse({"detail": message}, error.status_code, headers=dict(error.headers or {}))


async def _store_unavailable(request: Request, error: Exception) -> Response:
    # Only the kind: the message may quote the command, and with it the id of a session.
    logger.error("redis unavailable: %s", type(error).__name__)
    # Sign-in and limits need Redis: refuse rather than let requests through unchecked.
    return JSONResponse({"detail": MESSAGES[503]}, 503)


async def _odd_value(request: Request, error: Exception) -> Response:
    """A number too large for its column or a zero byte: nothing is stored under such a value."""
    # 22 is the class of data errors; the driver refuses some values itself, without a code.
    cause = getattr(error, "orig", None)
    code = str(getattr(cause, "sqlstate", None) or "")
    if type(cause).__name__ != "DataError" and not code.startswith("22"):
        raise error
    if request.method != "GET":
        return JSONResponse({"detail": "Проверьте, что введено в форму."}, 422)
    return JSONResponse({"detail": MESSAGES[404]}, 404)


def add_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(DBAPIError, _odd_value)
    app.add_exception_handler(RedisError, _store_unavailable)
