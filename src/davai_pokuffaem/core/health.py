"""Readiness check for the services the application cannot work without."""

import asyncio
import logging
from collections.abc import Awaitable

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

router = APIRouter()
logger = logging.getLogger(__name__)

CHECK_TIMEOUT_SECONDS = 2.0


async def _ping_database(engine: AsyncEngine) -> None:
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))


async def _status(name: str, check: Awaitable[object]) -> str:
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_SECONDS):
            await check
    except Exception:
        # Any failure means "not ready"; the reason goes to the log, not to the caller.
        logger.exception("health check failed: %s", name)
        return "unavailable"
    return "ok"


@router.get("/health")
async def health(request: Request, response: Response) -> dict[str, str]:
    state = request.app.state
    database, redis = await asyncio.gather(
        _status("database", _ping_database(state.engine)),
        _status("redis", state.redis.ping()),
    )
    result = {"database": database, "redis": redis}
    if "unavailable" in result.values():
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return result
