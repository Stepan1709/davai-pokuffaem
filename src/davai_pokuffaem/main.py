"""Application factory. Run with `uvicorn --factory davai_pokuffaem.main:create_app`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import create_async_engine

from davai_pokuffaem.core import health
from davai_pokuffaem.settings import Settings
from davai_pokuffaem.web import routes


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.engine = create_async_engine(
            settings.database_url.get_secret_value(), pool_pre_ping=True
        )
        app.state.redis = Redis.from_url(settings.redis_url.get_secret_value())
        yield
        await app.state.redis.aclose()
        await app.state.engine.dispose()

    show_docs = settings.app_env != "prod"
    app = FastAPI(
        title="Davai Pokuffaem",
        lifespan=lifespan,
        docs_url="/docs" if show_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if show_docs else None,
    )
    app.mount("/static", StaticFiles(directory=routes.WEB_DIR / "static"), name="static")
    app.include_router(health.router)
    app.include_router(routes.router)
    return app
