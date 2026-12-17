"""Give a role from the server console; this is how the first administrator appears.

python -m davai_pokuffaem.accounts.set_role cook@example.com admin
"""

import argparse
import asyncio
import sys

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from davai_pokuffaem.accounts import roles
from davai_pokuffaem.settings import Settings


async def _assign(settings: Settings, email: str, role: str) -> None:
    engine = create_async_engine(settings.database_url.get_secret_value(), hide_parameters=True)
    try:
        async with AsyncSession(engine) as db:
            await roles.assign(db, None, email, role)
    finally:
        await engine.dispose()


def main(arguments: list[str], settings: Settings | None = None) -> int:
    parser = argparse.ArgumentParser(description="Назначить роль пользователю.")
    parser.add_argument("email")
    parser.add_argument("role", choices=list(roles.ROLES))
    try:
        options = parser.parse_args(arguments)
    except SystemExit as error:
        return int(error.code or 0)
    try:
        asyncio.run(_assign(settings or Settings(), options.email, options.role))
    except roles.RoleError as error:
        print(error, file=sys.stderr)
        return 1
    print("Роль назначена.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
