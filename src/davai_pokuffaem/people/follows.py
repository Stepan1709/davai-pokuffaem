"""Following people: a follow, a request to a closed profile, its answer, the lists."""

from dataclasses import dataclass

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core import notifications
from davai_pokuffaem.core.storage import Storage
from davai_pokuffaem.people import service
from davai_pokuffaem.people.models import ACTIVE, PENDING, Follow

LIST_LIMIT = 200
NONE = "none"


@dataclass(frozen=True)
class Counts:
    followers: int
    following: int


async def status(db: AsyncSession, follower_id: int, followee_id: int) -> str:
    found = await db.scalar(
        select(Follow.status).where(
            Follow.follower_id == follower_id, Follow.followee_id == followee_id
        )
    )
    return found or NONE


async def counts(db: AsyncSession, user_id: int) -> Counts:
    followers = await db.scalar(
        select(func.count()).where(Follow.followee_id == user_id, Follow.status == ACTIVE)
    )
    following = await db.scalar(
        select(func.count()).where(Follow.follower_id == user_id, Follow.status == ACTIVE)
    )
    return Counts(followers or 0, following or 0)


async def follow(db: AsyncSession, follower: User, followee: User) -> str:
    """Follow at once, or ask a closed profile; doing it again changes nothing."""
    if follower.id == followee.id:
        return NONE
    wanted = PENDING if followee.closed else ACTIVE
    inserted = await db.scalar(
        insert(Follow)
        .values(follower_id=follower.id, followee_id=followee.id, status=wanted)
        .on_conflict_do_nothing()
        .returning(Follow.status)
    )
    if inserted == ACTIVE:
        await notifications.tell(
            db,
            followee.id,
            follower.id,
            notifications.FOLLOWER,
            f"@{follower.handle} подписался на вас.",
            f"/u/{follower.handle}",
        )
    elif inserted == PENDING:
        await notifications.tell(
            db,
            followee.id,
            follower.id,
            notifications.FOLLOW_REQUEST,
            f"@{follower.handle} просит разрешения подписаться на вас.",
            "/my/requests",
        )
    await db.commit()
    return await status(db, follower.id, followee.id)


async def unfollow(db: AsyncSession, follower_id: int, followee_id: int) -> None:
    """Stop following, or take back a request."""
    await db.execute(
        delete(Follow).where(Follow.follower_id == follower_id, Follow.followee_id == followee_id)
    )
    await db.commit()


async def answer(db: AsyncSession, owner: User, follower: User, accept: bool) -> None:
    """Accept or decline a request to follow the owner."""
    pending = (Follow.follower_id == follower.id, Follow.followee_id == owner.id)
    if accept:
        done = await db.execute(
            update(Follow).where(*pending, Follow.status == PENDING).values(status=ACTIVE)
        )
        if done.rowcount:  # type: ignore[attr-defined]
            await notifications.tell(
                db,
                follower.id,
                owner.id,
                notifications.FOLLOW_ACCEPTED,
                f"@{owner.handle} принял вашу заявку на подписку.",
                f"/u/{owner.handle}",
            )
    else:
        await db.execute(delete(Follow).where(*pending, Follow.status == PENDING))
    await db.commit()


async def remove_follower(db: AsyncSession, owner_id: int, follower_id: int) -> None:
    await db.execute(
        delete(Follow).where(Follow.follower_id == follower_id, Follow.followee_id == owner_id)
    )
    await db.commit()


async def _faces(
    db: AsyncSession, storage: Storage, joined_on: object, where: list[object]
) -> list[service.Face]:
    people = await db.scalars(
        select(User)
        .join(Follow, joined_on)  # type: ignore[arg-type]
        .where(*where)  # type: ignore[arg-type]
        .order_by(Follow.created_at.desc())
        .limit(LIST_LIMIT)
    )
    return [service.face(person, storage) for person in people]


async def followers(db: AsyncSession, storage: Storage, user_id: int) -> list[service.Face]:
    return await _faces(
        db,
        storage,
        Follow.follower_id == User.id,
        [Follow.followee_id == user_id, Follow.status == ACTIVE],
    )


async def following(db: AsyncSession, storage: Storage, user_id: int) -> list[service.Face]:
    return await _faces(
        db,
        storage,
        Follow.followee_id == User.id,
        [Follow.follower_id == user_id, Follow.status == ACTIVE],
    )


async def requests(db: AsyncSession, storage: Storage, user_id: int) -> list[service.Face]:
    return await _faces(
        db,
        storage,
        Follow.follower_id == User.id,
        [Follow.followee_id == user_id, Follow.status == PENDING],
    )


async def may_see_closed(db: AsyncSession, person: User, viewer_id: int | None) -> bool:
    """What a closed profile hides (posts, lists) opens to its owner and approved followers."""
    if not person.closed or viewer_id == person.id:
        return True
    return viewer_id is not None and await status(db, viewer_id, person.id) == ACTIVE


async def follows_anyone(db: AsyncSession, user_id: int) -> bool:
    found = await db.scalar(
        select(Follow.followee_id)
        .where(Follow.follower_id == user_id, Follow.status == ACTIVE)
        .limit(1)
    )
    return found is not None
