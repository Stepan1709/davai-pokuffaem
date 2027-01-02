"""Application factory. Run with `uvicorn --factory davai_pokuffaem.main:create_app`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from davai_pokuffaem.accounts import external, external_routes
from davai_pokuffaem.accounts import routes as accounts_routes
from davai_pokuffaem.ai import providers
from davai_pokuffaem.boards import routes as board_routes
from davai_pokuffaem.boards import shopping as board_shopping
from davai_pokuffaem.catalog import routes as catalog_routes
from davai_pokuffaem.challenges import routes as challenge_routes
from davai_pokuffaem.collections import routes as collection_routes
from davai_pokuffaem.content import routes as content_routes
from davai_pokuffaem.core import health, notifications, storage
from davai_pokuffaem.core.logs import RequestLogMiddleware, configure_logging
from davai_pokuffaem.feed import routes as feed_routes
from davai_pokuffaem.feedback import routes as feedback_routes
from davai_pokuffaem.goals import routes as goal_routes
from davai_pokuffaem.ingredients import routes as ingredient_routes
from davai_pokuffaem.match import routes as match_routes
from davai_pokuffaem.moderation import routes as moderation_routes
from davai_pokuffaem.people import routes as people_routes
from davai_pokuffaem.plans import routes as plan_routes
from davai_pokuffaem.popularity import routes as popularity_routes
from davai_pokuffaem.posts import routes as post_routes
from davai_pokuffaem.profiles import routes as profile_routes
from davai_pokuffaem.recipes import cooked as cooked_routes
from davai_pokuffaem.recipes import favorites as favorite_routes
from davai_pokuffaem.recipes import routes as recipe_routes
from davai_pokuffaem.settings import Settings
from davai_pokuffaem.shopping import routes as shopping_routes
from davai_pokuffaem.snaps import routes as snap_routes
from davai_pokuffaem.stats import routes as stats_routes
from davai_pokuffaem.streaks import routes as streak_routes
from davai_pokuffaem.talk import routes as talk_routes
from davai_pokuffaem.together import routes as together_routes
from davai_pokuffaem.top import routes as top_routes
from davai_pokuffaem.web import admin, api
from davai_pokuffaem.web.errors import add_error_handlers
from davai_pokuffaem.year import routes as year_routes


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    configure_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.engine = create_async_engine(
            settings.database_url.get_secret_value(),
            pool_pre_ping=True,
            # Error messages end up in logs; keep e-mails and hashes out of them.
            hide_parameters=True,
        )
        app.state.sessionmaker = async_sessionmaker(app.state.engine, expire_on_commit=False)
        app.state.redis = Redis.from_url(settings.redis_url.get_secret_value())
        cache_url = settings.cache_redis_url.get_secret_value()
        app.state.cache = Redis.from_url(cache_url) if cache_url else app.state.redis
        yield
        await app.state.cache.aclose()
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
    app.state.ai = providers.build(settings.ai_provider)
    app.state.providers = external.build(settings)
    app.state.storage = storage.build(settings)
    app.state.avatars = storage.build_avatars(settings)
    app.include_router(health.router)
    app.include_router(api.router)
    app.include_router(accounts_routes.router)
    app.include_router(admin.router)
    app.include_router(ingredient_routes.router)
    app.include_router(ingredient_routes.admin_router)
    app.include_router(recipe_routes.router)
    app.include_router(recipe_routes.public)
    app.include_router(recipe_routes.admin_router)
    app.include_router(moderation_routes.router)
    app.include_router(moderation_routes.public)
    app.include_router(notifications.router)
    app.include_router(profile_routes.router)
    app.include_router(people_routes.router)
    app.include_router(post_routes.router)
    app.include_router(talk_routes.router)
    app.include_router(snap_routes.router)
    app.include_router(popularity_routes.router)
    app.include_router(feed_routes.router)
    app.include_router(stats_routes.router)
    app.include_router(catalog_routes.router)
    app.include_router(collection_routes.router)
    app.include_router(content_routes.router)
    app.include_router(favorite_routes.router)
    app.include_router(cooked_routes.router)
    app.include_router(match_routes.router)
    app.include_router(shopping_routes.router)
    app.include_router(together_routes.router)
    app.include_router(streak_routes.router)
    app.include_router(year_routes.router)
    app.include_router(goal_routes.router)
    app.include_router(plan_routes.router)
    app.include_router(top_routes.router)
    app.include_router(board_routes.router)
    app.include_router(board_shopping.router)
    app.include_router(challenge_routes.router)
    app.include_router(challenge_routes.admin_router)
    app.include_router(feedback_routes.router)
    app.include_router(external_routes.router)
    app.include_router(feedback_routes.admin_router)
    app.include_router(content_routes.admin_router)
    app.include_router(collection_routes.admin_router)
    add_error_handlers(app)
    app.add_middleware(RequestLogMiddleware)
    return app
