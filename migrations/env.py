import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from davai_pokuffaem.accounts import models  # noqa: F401 - registers the tables
from davai_pokuffaem.ai import ledger as ai_ledger  # noqa: F401
from davai_pokuffaem.awards import models as award_models  # noqa: F401
from davai_pokuffaem.boards import models as board_models  # noqa: F401
from davai_pokuffaem.catalog import models as catalog_models  # noqa: F401
from davai_pokuffaem.challenges import models as challenge_models  # noqa: F401
from davai_pokuffaem.collections import models as collection_models  # noqa: F401

# Importing the modules registers their tables.
from davai_pokuffaem.core import (  # noqa: F401
    audit,
    notifications,
    queue,
    site_settings,
)
from davai_pokuffaem.core import cache as cache_model  # noqa: F401
from davai_pokuffaem.core.db import Base
from davai_pokuffaem.feedback import models as feedback_models  # noqa: F401
from davai_pokuffaem.goals import models as goal_models  # noqa: F401
from davai_pokuffaem.ingredients import models as ingredient_models  # noqa: F401
from davai_pokuffaem.match import models as match_models  # noqa: F401
from davai_pokuffaem.moderation import models as moderation_models  # noqa: F401
from davai_pokuffaem.plans import models as plan_models  # noqa: F401
from davai_pokuffaem.profiles import models as profile_models  # noqa: F401
from davai_pokuffaem.recipes import models as recipe_models  # noqa: F401
from davai_pokuffaem.settings import Settings
from davai_pokuffaem.shopping import models as shopping_models  # noqa: F401
from davai_pokuffaem.snaps import models as snap_models  # noqa: F401
from davai_pokuffaem.streaks import models as streak_models  # noqa: F401
from davai_pokuffaem.together import models as together_models  # noqa: F401
from davai_pokuffaem.year import models as year_models  # noqa: F401

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config
# "%" would be read as interpolation by configparser.
config.set_main_option(
    "sqlalchemy.url", Settings().database_url.get_secret_value().replace("%", "%%")
)

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    # Keep the application loggers when migrations run inside an existing process.
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """In this scenario we need to create an Engine
    and associate a connection with the context.

    """

    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""

    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
