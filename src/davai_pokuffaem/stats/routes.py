"""The statistics page: its owner alone sees it."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import require_user
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.stats import models as _models  # noqa: F401 (the table)
from davai_pokuffaem.stats import service
from davai_pokuffaem.web.pages import render

router = APIRouter()


@router.get("/my/stats")
async def page(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(require_user)],
    period: str = "week",
) -> Response:
    context: dict[str, object] = {"stats": await service.of(db, user.id, period)}
    return await render(
        request, "stats.html", context, headers={"Cache-Control": "private, no-store"}
    )
