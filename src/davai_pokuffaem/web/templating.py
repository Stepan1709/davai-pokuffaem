"""Template environment shared by every module that renders pages."""

from pathlib import Path

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from fastapi.templating import Jinja2Templates

from davai_pokuffaem.core.sessions import current_session
from davai_pokuffaem.web.plain import plain

WEB_DIR = Path(__file__).parent

templates = Jinja2Templates(directory=WEB_DIR / "templates")


def wants_json(request: Request) -> bool:
    """The site asks for the data of a page; a browser that opens the address asks for HTML."""
    return request.url.path.startswith("/api/") or "application/json" in request.headers.get(
        "accept", ""
    )


async def render(
    request: Request,
    name: str,
    context: dict[str, object] | None = None,
    status_code: int = 200,
    headers: dict[str, str] | None = None,
) -> Response:
    context = dict(context or {})
    if wants_json(request):
        body = {"page": name, **plain(context, drop=("request", "session"))}
        return JSONResponse(body, status_code, headers=headers)
    if "session" not in context:
        context["session"] = await current_session(request)
    return templates.TemplateResponse(
        request, name, context, status_code=status_code, headers=headers
    )
