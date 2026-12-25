"""One's own streak has one switch: to let a week off."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, status
from fastapi.responses import JSONResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import require_confirmed
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.streaks import service

router = APIRouter(prefix="/my/streak")


@router.post("/freeze", dependencies=[Depends(verify_csrf)])
async def freeze(
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(require_confirmed)],
    week: Annotated[str, Form()] = "this",
) -> Response:
    try:
        await service.freeze(db, user.id, week)
    except service.StreakError as error:
        await db.rollback()
        return JSONResponse({"error": str(error)}, status.HTTP_422_UNPROCESSABLE_CONTENT)
    await db.commit()
    return JSONResponse({"ok": True})
