"""Who a person is when they come through another service: sign up, sign in, link, unlink."""

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.external import ExternalIdentity
from davai_pokuffaem.accounts.models import AuthIdentity, Consent, User
from davai_pokuffaem.accounts.service import POLICY_CONSENT, POLICY_VERSION, normalize_email
from davai_pokuffaem.people import handles


class ConsentRequiredError(Exception):
    """A new account needs the consent with the policy."""


class AlreadyLinkedError(Exception):
    """The identity belongs to another account."""


class LastWayInError(Exception):
    """The only way to sign in cannot be removed."""


async def _owner(db: AsyncSession, identity: ExternalIdentity) -> int | None:
    found: int | None = await db.scalar(
        select(AuthIdentity.user_id).where(
            AuthIdentity.provider == identity.provider, AuthIdentity.subject == identity.subject
        )
    )
    return found


async def sign_in_or_register(db: AsyncSession, identity: ExternalIdentity, consent: bool) -> int:
    """The user of this identity; a person seen for the first time gets a new account.

    An address is never matched to an existing account: only the signed-in owner links.
    """
    if (known := await _owner(db, identity)) is not None:
        return known
    if not consent:
        raise ConsentRequiredError
    email = None
    if identity.email and identity.email_verified:
        email = normalize_email(identity.email)
        if await db.scalar(select(User.id).where(User.email == email)):
            email = None
    # The service confirmed the person, so the account has full rights at once.
    user = User(
        email=email,
        email_confirmed_at=func.now(),
        handle=await handles.free(db, email or identity.name or ""),
    )
    db.add(user)
    try:
        await db.flush()
        db.add(AuthIdentity(user_id=user.id, provider=identity.provider, subject=identity.subject))
        db.add(Consent(user_id=user.id, kind=POLICY_CONSENT, version=POLICY_VERSION))
        await db.commit()
    except IntegrityError:
        # The same person came back twice at once: the other request made the account.
        await db.rollback()
        if (known := await _owner(db, identity)) is not None:
            return known
        raise
    return user.id


async def link(db: AsyncSession, user_id: int, identity: ExternalIdentity) -> None:
    owner = await _owner(db, identity)
    if owner == user_id:
        return
    if owner is not None:
        raise AlreadyLinkedError
    db.add(AuthIdentity(user_id=user_id, provider=identity.provider, subject=identity.subject))
    try:
        await db.commit()
    except IntegrityError as error:
        await db.rollback()
        raise AlreadyLinkedError from error


async def linked(db: AsyncSession, user_id: int) -> list[str]:
    rows = await db.scalars(
        select(AuthIdentity.provider)
        .where(AuthIdentity.user_id == user_id)
        .order_by(AuthIdentity.id)
    )
    return list(rows)


async def unlink(db: AsyncSession, user_id: int, provider: str) -> None:
    rows = list(await db.scalars(select(AuthIdentity).where(AuthIdentity.user_id == user_id)))
    mine = [row for row in rows if row.provider == provider]
    if not mine:
        return
    if len(rows) - len(mine) < 1:
        raise LastWayInError
    for row in mine:
        await db.delete(row)
    await db.commit()
