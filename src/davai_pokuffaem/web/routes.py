"""Site pages that belong to no module."""

from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse

from davai_pokuffaem.web.templating import render

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
async def home(request: Request) -> Response:
    return await render(request, "home.html")


@router.get("/policy", response_class=HTMLResponse)
async def policy(request: Request) -> Response:
    return await render(request, "policy.html")
