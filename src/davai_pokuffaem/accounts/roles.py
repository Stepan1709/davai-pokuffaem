"""Staff roles."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.accounts.service import normalize_email
from davai_pokuffaem.core import audit

USER = "user"
EDITOR = "editor"
MODERATOR = "moderator"
ADMIN = "admin"
ROLES = {
    USER: "пользователь",
    EDITOR: "редактор подборок",
    MODERATOR: "модератор",
    ADMIN: "администратор",
}


class RoleError(Exception):
    pass


async def assign(db: AsyncSession, actor_id: int | None, email: str, role: str) -> None:
    if role not in ROLES:
        raise RoleError("Неизвестная роль.")
    email = normalize_email(email)
    # isprintable: PostgreSQL refuses some control characters.
    user = await db.scalar(select(User).where(User.email == email)) if email.isprintable() else None
    if user is None:
        raise RoleError("Пользователя с такой почтой нет.")
    if user.id == actor_id and role != user.role:
        # Otherwise the last administrator could lock everyone out.
        raise RoleError("Нельзя менять роль у самого себя.")
    if user.role == role:
        return
    audit.record(
        db, actor_id, "user.role_changed", f"user:{user.id}", {"old": user.role, "new": role}
    )
    user.role = role
    await db.commit()
