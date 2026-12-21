"""The data of a page, as the site asks for it. Pages themselves are drawn by the site."""

from fastapi import Request, Response
from fastapi.responses import JSONResponse

from davai_pokuffaem.web.plain import plain


async def render(
    request: Request,
    name: str,
    context: dict[str, object] | None = None,
    status_code: int = 200,
    headers: dict[str, str] | None = None,
) -> Response:
    """Answer with what a page shows: its name and its data, without what only a template used."""
    body = {"page": name, **plain(dict(context or {}), drop=("request", "session"))}
    return JSONResponse(body, status_code, headers=headers)
