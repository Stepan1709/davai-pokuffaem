"""Template environment shared by every module that renders pages."""

from pathlib import Path

from fastapi import Request, Response
from fastapi.templating import Jinja2Templates

from davai_pokuffaem.core.sessions import current_session

WEB_DIR = Path(__file__).parent

templates = Jinja2Templates(directory=WEB_DIR / "templates")


async def render(
    request: Request,
    name: str,
    context: dict[str, object] | None = None,
    status_code: int = 200,
    headers: dict[str, str] | None = None,
) -> Response:
    context = dict(context or {})
    if "session" not in context:
        context["session"] = await current_session(request)
    return templates.TemplateResponse(
        request, name, context, status_code=status_code, headers=headers
    )
