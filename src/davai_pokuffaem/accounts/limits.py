"""How often a person may do what others are told of or what costs the server work."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import require_user
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core import site_settings
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.core.limits import Rule, enforce_set

HOUR = 60 * 60


def per_user(rule: Rule) -> Callable[..., Awaitable[None]]:
    """A dependency that counts the request against the rule. A forged form is not counted."""

    async def check(
        request: Request,
        db: Annotated[AsyncSession, Depends(get_db)],
        _: Annotated[object, Depends(verify_csrf)],
        user: Annotated[User, Depends(require_user)],
    ) -> None:
        await enforce_set(request.app.state.redis, db, rule, str(user.id))

    return check


# Likes of everything together, the votes of a board among them.
liking = per_user(Rule("like-user", site_settings.LIKES_PER_USER, HOUR))
following = per_user(Rule("follow-user", site_settings.FOLLOWS_PER_USER, HOUR))
cooking = per_user(Rule("cooked-user", site_settings.COOKED_PER_USER, HOUR))
