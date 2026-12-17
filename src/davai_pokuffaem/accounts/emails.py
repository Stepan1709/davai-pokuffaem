"""Account letters: queued by the site, written and sent by the worker."""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from davai_pokuffaem.accounts import tokens
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core import mail, queue
from davai_pokuffaem.settings import Settings

KIND = "account_email"

LETTERS = {
    tokens.CONFIRM_EMAIL: (
        "Подтвердите почту",
        "Чтобы подтвердить почту на сайте «Давай покуфаем», откройте ссылку:\n\n"
        "{url}/auth/confirm?token={token}\n\n"
        "Ссылка действует 3 дня. Если вы не регистрировались, ничего не делайте.",
    ),
    tokens.RESET_PASSWORD: (
        "Восстановление пароля",
        "Чтобы задать новый пароль на сайте «Давай покуфаем», откройте ссылку:\n\n"
        "{url}/auth/reset?token={token}\n\n"
        "Ссылка действует 1 час и только один раз. Если вы не просили её, ничего не делайте.",
    ),
}


async def enqueue(db: AsyncSession, user_id: int, purpose: str) -> None:
    await queue.enqueue(
        db,
        KIND,
        {"user_id": user_id, "purpose": purpose},
        dedup_key=f"{KIND}:{purpose}:{user_id}",
    )


def handlers(
    settings: Settings, sessions: async_sessionmaker[AsyncSession]
) -> dict[str, queue.Handler]:
    async def send(payload: dict[str, object]) -> None:
        user_id, purpose = payload["user_id"], str(payload["purpose"])
        async with sessions() as db:
            user = await db.get(User, user_id)
            if user is None or user.email is None:
                return
            if purpose == tokens.CONFIRM_EMAIL and user.email_confirmed_at:
                return
            # The token is made here, so that it never lies in the queue. A retry replaces it.
            token = await tokens.issue(db, user.id, purpose)
            await db.commit()
        subject, body = LETTERS[purpose]
        url = settings.public_url.rstrip("/")
        await mail.send_mail(settings, user.email, subject, body.format(url=url, token=token))

    return {KIND: send}
