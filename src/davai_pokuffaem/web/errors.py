"""HTML error pages."""

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from starlette.exceptions import HTTPException

from davai_pokuffaem.web.templating import render

MESSAGES = {
    404: "Такой страницы нет.",
    405: "Так эту страницу открыть нельзя.",
    503: "Сервис временно недоступен. Попробуйте чуть позже.",
}


def _wants_json(request: Request) -> bool:
    return request.url.path.startswith("/api/") or "application/json" in request.headers.get(
        "accept", ""
    )


async def _http_error(request: Request, error: Exception) -> Response:
    assert isinstance(error, HTTPException)  # noqa: S101 - narrows the type for mypy
    message = MESSAGES.get(error.status_code, error.detail)
    if _wants_json(request):
        return JSONResponse(
            {"detail": message}, error.status_code, headers=dict(error.headers or {})
        )
    return await render(
        request,
        "error.html",
        {"message": message},
        status_code=error.status_code,
        headers=dict(error.headers or {}),
    )


async def _store_unavailable(request: Request, error: Exception) -> Response:
    if _wants_json(request):
        return JSONResponse({"detail": MESSAGES[503]}, 503)
    # Sign-in and limits need Redis: refuse rather than let requests through unchecked.
    return await render(
        request, "error.html", {"message": MESSAGES[503], "session": None}, status_code=503
    )


def add_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(RedisError, _store_unavailable)
