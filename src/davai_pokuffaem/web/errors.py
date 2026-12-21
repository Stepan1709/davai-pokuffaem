"""Errors as JSON: the site shows them in its own way."""

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from starlette.exceptions import HTTPException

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
    # Sign-in and limits need Redis: refuse rather than let requests through unchecked.
    return JSONResponse({"detail": MESSAGES[503]}, 503)


def add_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(RedisError, _store_unavailable)
