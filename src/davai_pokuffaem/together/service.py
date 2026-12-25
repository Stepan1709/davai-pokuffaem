"""How a streak lives: weeks are counted, forgiven once, reminded of and rewarded.

A week is done when each of the two has cooked at least once: a mark «Я приготовил» or a post
with a recipe. What is stored goes up to the last week counted; anyone who looks counts on
from there, and the worker writes it down and tells the two.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta

from sqlalchemy import func, or_, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.core import notifications
from davai_pokuffaem.core.clock import ZONE
from davai_pokuffaem.core.storage import Storage
from davai_pokuffaem.people import follows, handles
from davai_pokuffaem.people import service as people
from davai_pokuffaem.together.models import ACTIVE, ENDED, INVITED, Streak, StreakBadge

LIMIT = 10
ROUND = (4, 12, 26, 52)
WEEK = timedelta(weeks=1)
FREEZE_EVERY = timedelta(weeks=12)
# From Saturday morning on, the week is called coming to its end.
LATE = timedelta(days=5, hours=10)
PAGE = "/my/together"

Done = set[tuple[int, date]]


class StreakError(Exception):
    """Says to the person why it was not done."""


def now() -> datetime:
    return datetime.now(ZONE)


def monday(at: datetime) -> date:
    day = at.astimezone(ZONE).date()
    return day - timedelta(days=day.weekday())


def is_late(at: datetime) -> bool:
    return at - datetime.combine(monday(at), time(), ZONE) >= LATE


def in_weeks(count: int) -> str:
    """«1 неделя», «3 недели», «12 недель»."""
    tens, last = count % 100, count % 10
    if last == 1 and tens != 11:
        return f"{count} неделя"
    few = last in (2, 3, 4) and tens not in (12, 13, 14)
    return f"{count} {'недели' if few else 'недель'}"


# --- counting


@dataclass
class State:
    length: int
    best: int
    counted_week: date
    frozen_week: date | None
    # How long it was when it went out, if it did.
    lost: int = 0


def counted(streak: Streak, done: Done, this_week: date) -> State:
    """The streak with every week that is over by now."""
    state = State(
        streak.length, streak.best, streak.counted_week or this_week - WEEK, streak.frozen_week
    )
    while state.counted_week + WEEK < this_week:
        week = state.counted_week = state.counted_week + WEEK
        if _both(streak, done, week):
            state.length += 1
            state.best = max(state.best, state.length)
            if state.frozen_week == week:
                # It was not needed, so it is not spent.
                state.frozen_week = None
        elif state.frozen_week != week:
            state.lost = state.length or state.lost
            state.length = 0
    return state


def _both(streak: Streak, done: Done, week: date) -> bool:
    return (streak.first_id, week) in done and (streak.second_id, week) in done


_DONE = text("""
SELECT DISTINCT user_id, date_trunc('week', at AT TIME ZONE 'Europe/Moscow')::date AS week
  FROM (SELECT user_id, cooked_at AS at FROM cooked
        UNION ALL
        SELECT p.author_id, p.created_at FROM post p
         WHERE NOT p.hidden AND EXISTS (SELECT 1 FROM post_recipe pr WHERE pr.post_id = p.id)) e
 WHERE user_id = ANY(:people) AND at >= :since""")


async def _done(db: AsyncSession, streaks: Sequence[Streak], this_week: date) -> Done:
    """Who cooked in which week, since the first week that is not counted yet."""
    if not streaks:
        return set()
    since = min((s.counted_week or this_week) for s in streaks)
    rows = await db.execute(
        _DONE,
        {
            "people": list({id_ for s in streaks for id_ in (s.first_id, s.second_id)}),
            "since": datetime.combine(since, time(), ZONE),
        },
    )
    return {(row.user_id, row.week) for row in rows}


# Of a pair where one has stopped following the other; also when a profile was closed since.
_APART = """status <> 'ended' AND (
    SELECT count(*) FROM follow f WHERE f.status = 'active'
       AND ((f.follower_id = streak.first_id AND f.followee_id = streak.second_id)
         OR (f.follower_id = streak.second_id AND f.followee_id = streak.first_id))) < 2"""


async def _end_apart(db: AsyncSession) -> None:
    await db.execute(text(f"UPDATE streak SET status = 'ended' WHERE {_APART}"))  # noqa: S608


async def tick(db: AsyncSession) -> None:
    """The work of the worker: count the weeks that are over, remind, reward."""
    await _end_apart(db)
    at = now()
    this_week = monday(at)
    streaks = (
        await db.scalars(
            select(Streak).where(Streak.status == ACTIVE).order_by(Streak.id).with_for_update()
        )
    ).all()
    done = await _done(db, streaks, this_week)
    ids = {id_ for s in streaks for id_ in (s.first_id, s.second_id)}
    names: dict[int, str] = {}
    for row in await db.execute(select(User.id, User.handle).where(User.id.in_(ids))):
        names[row.id] = row.handle
    for streak in streaks:
        state = counted(streak, done, this_week)
        streak.length, streak.best = state.length, state.best
        streak.counted_week, streak.frozen_week = state.counted_week, state.frozen_week
        length = state.length + _both(streak, done, this_week)
        for me, other in _sides(streak):
            if state.lost:
                notifications.add(db, me, _lost_text(names[other], state.lost), PAGE)
            await _reward(db, me, other, names[other], length)
            if (
                is_late(at)
                and length
                and (me, this_week) not in done
                and state.frozen_week != this_week
                and _mark(streak, me, "reminded") != this_week
            ):
                setattr(streak, _field(streak, me, "reminded"), this_week)
                notifications.add(
                    db,
                    me,
                    "Неделя заканчивается, а вы ещё не отметили «Я приготовил»."
                    f" На кону серия с @{names[other]}: {in_weeks(length)}.",
                    PAGE,
                )
    await db.commit()


async def _reward(db: AsyncSession, me: int, other: int, name: str, length: int) -> None:
    for weeks in ROUND:
        if length < weeks:
            return
        new = await db.scalar(
            insert(StreakBadge)
            .values(user_id=me, partner_id=other, weeks=weeks)
            .on_conflict_do_nothing()
            .returning(StreakBadge.id)
        )
        if new is not None:
            notifications.add(
                db, me, f"Вы готовите вместе с @{name} {in_weeks(weeks)}! Значок в профиле.", PAGE
            )


def _sides(streak: Streak) -> tuple[tuple[int, int], tuple[int, int]]:
    return (streak.first_id, streak.second_id), (streak.second_id, streak.first_id)


def _field(streak: Streak, person_id: int, what: str) -> str:
    return f"{'first' if person_id == streak.first_id else 'second'}_{what}"


def _mark(streak: Streak, person_id: int, what: str) -> date | None:
    week: date | None = getattr(streak, _field(streak, person_id, what))
    return week


# --- changing


async def _own(db: AsyncSession, user_id: int, streak_id: int, *statuses: str) -> Streak | None:
    return await db.scalar(
        select(Streak)
        .where(
            Streak.id == streak_id,
            Streak.status.in_(statuses),
            or_(Streak.first_id == user_id, Streak.second_id == user_id),
        )
        .with_for_update()
    )


async def _taken(db: AsyncSession, user_id: int) -> int:
    """Streaks of a person and invitations sent by them; those received take no place."""
    count = await db.scalar(
        select(func.count()).where(
            or_(
                Streak.first_id == user_id,
                (Streak.second_id == user_id) & (Streak.status == ACTIVE),
            ),
            Streak.status != ENDED,
        )
    )
    return count or 0


async def _friends(db: AsyncSession, one: int, other: int) -> bool:
    return (
        await follows.status(db, one, other) == ACTIVE
        and await follows.status(db, other, one) == ACTIVE
    )


async def invite(db: AsyncSession, user: User, handle: str) -> None:
    # The row of the inviter is locked: two invitations at once do not pass the limit.
    await db.execute(select(User.id).where(User.id == user.id).with_for_update())
    friend = await db.scalar(select(User).where(User.handle == handles.normalize(handle)))
    if friend is None or friend.id == user.id or not await _friends(db, user.id, friend.id):
        raise StreakError(
            "Готовить вместе можно с тем, на кого вы подписаны и кто подписан на вас."
        )
    if await _taken(db, user.id) >= LIMIT:
        raise StreakError(f"Серий и приглашений может быть не больше {LIMIT}.")
    await _end_apart(db)
    db.add(Streak(first_id=user.id, second_id=friend.id))
    try:
        await db.flush()
    except IntegrityError:
        raise StreakError("С этим человеком серия уже есть или ждёт ответа.") from None
    await notifications.tell(
        db,
        friend.id,
        user.id,
        notifications.STREAK_INVITE,
        f"@{user.handle} зовёт вас готовить вместе: каждую неделю, каждый у себя.",
        PAGE,
    )


async def accept(db: AsyncSession, user: User, streak_id: int) -> bool:
    streak = await _own(db, user.id, streak_id, INVITED)
    if streak is None or streak.second_id != user.id:
        return False
    if not await _friends(db, streak.first_id, user.id):
        raise StreakError("Вы больше не подписаны друг на друга.")
    if await _taken(db, user.id) >= LIMIT:
        raise StreakError(f"Серий может быть не больше {LIMIT}. Завершите одну из своих.")
    streak.status = ACTIVE
    streak.counted_week = monday(now()) - WEEK
    await notifications.tell(
        db,
        streak.first_id,
        user.id,
        notifications.STREAK_ACCEPTED,
        f"@{user.handle} теперь готовит вместе с вами. Отметьтесь оба на этой неделе!",
        PAGE,
    )
    return True


async def decline(db: AsyncSession, user_id: int, streak_id: int) -> bool:
    """Refuse an invitation, or take one's own back; nobody is told."""
    streak = await _own(db, user_id, streak_id, INVITED)
    if streak is None:
        return False
    await db.delete(streak)
    return True


async def end(db: AsyncSession, user_id: int, streak_id: int) -> bool:
    streak = await _own(db, user_id, streak_id, ACTIVE)
    if streak is None:
        return False
    this_week = monday(now())
    done = await _done(db, [streak], this_week)
    state = counted(streak, done, this_week)
    streak.length, streak.best = state.length, state.best
    streak.counted_week = state.counted_week
    streak.status = ENDED
    return True


async def cheer(db: AsyncSession, user: User, streak_id: int) -> bool:
    streak = await _own(db, user.id, streak_id, ACTIVE)
    if streak is None:
        return False
    this_week = monday(now())
    other = streak.second_id if streak.first_id == user.id else streak.first_id
    if (other, this_week) in await _done(db, [streak], this_week):
        raise StreakError("На этой неделе блюдо уже отмечено, подбадривать не нужно.")
    if _mark(streak, user.id, "cheered") == this_week:
        raise StreakError("На этой неделе вы уже подбодрили. Дайте время приготовить!")
    setattr(streak, _field(streak, user.id, "cheered"), this_week)
    await notifications.tell(
        db,
        other,
        user.id,
        notifications.STREAK_CHEER,
        f"@{user.handle} верит в вас: приготовьте что-нибудь на этой неделе, и серия продолжится!",
        PAGE,
    )
    return True


async def freeze(db: AsyncSession, user_id: int, streak_id: int, which: str) -> bool:
    """Let this week or the next one off, or take that back while the week is not over."""
    streak = await _own(db, user_id, streak_id, ACTIVE)
    if streak is None:
        return False
    this_week = monday(now())
    if which == "off":
        if streak.frozen_week is not None and streak.frozen_week >= this_week:
            streak.frozen_week = None
        return True
    done = await _done(db, [streak], this_week)
    state = counted(streak, done, this_week)
    week = this_week + WEEK if which == "next" else this_week
    if not _may_freeze(state, week):
        raise StreakError("Заморозить серию можно раз в 12 недель.")
    # The weeks that are over are counted first: a former freeze may still matter for them.
    streak.length, streak.best = state.length, state.best
    if state.lost:
        await _tell_lost(db, streak, state.lost)
    streak.counted_week, streak.frozen_week = state.counted_week, week
    return True


async def _tell_lost(db: AsyncSession, streak: Streak, lost: int) -> None:
    for me, other in _sides(streak):
        name = await db.scalar(select(User.handle).where(User.id == other))
        notifications.add(db, me, _lost_text(name or "", lost), PAGE)


def _lost_text(name: str, lost: int) -> str:
    return (
        f"Серия с @{name} погасла, она длилась: {in_weeks(lost)}."
        " Приготовьте что-нибудь на этой неделе, и она начнётся заново."
    )


def _may_freeze(state: State, week: date) -> bool:
    return state.frozen_week is None or week >= state.frozen_week + FREEZE_EVERY


# --- showing


@dataclass
class Shown:
    id: int
    partner: people.Face
    # Weeks in a row, the current one included once both have cooked.
    length: int
    best: int
    me_done: bool
    partner_done: bool
    # "this" or "next" week is let off.
    frozen: str
    can_freeze: bool
    can_freeze_next: bool
    # The Monday from which it can be frozen again.
    freeze_from: date | None
    at_risk: bool
    can_cheer: bool


@dataclass
class Flame:
    """A streak on a profile, as anyone sees it."""

    partner: people.Face
    length: int
    best: int


async def _active(db: AsyncSession, user_id: int) -> list[Streak]:
    found = await db.scalars(
        select(Streak)
        .where(
            Streak.status == ACTIVE,
            or_(Streak.first_id == user_id, Streak.second_id == user_id),
            text(f"NOT ({_APART})"),
        )
        .order_by(Streak.id)
    )
    return list(found)


async def _people(db: AsyncSession, ids: set[int]) -> dict[int, User]:
    return {user.id: user for user in await db.scalars(select(User).where(User.id.in_(ids)))}


async def of(db: AsyncSession, storage: Storage, user_id: int) -> list[Shown]:
    at = now()
    this_week = monday(at)
    streaks = await _active(db, user_id)
    done = await _done(db, streaks, this_week)
    known = await _people(db, {id_ for s in streaks for id_ in (s.first_id, s.second_id)})
    shown = []
    for streak in streaks:
        other = streak.second_id if streak.first_id == user_id else streak.first_id
        state = counted(streak, done, this_week)
        length = state.length + _both(streak, done, this_week)
        frozen = {this_week: "this", this_week + WEEK: "next"}.get(
            state.frozen_week or date.min, ""
        )
        partner_done = (other, this_week) in done
        both = _both(streak, done, this_week)
        shown.append(
            Shown(
                id=streak.id,
                partner=people.face(known[other], storage),
                length=length,
                best=max(state.best, length),
                me_done=(user_id, this_week) in done,
                partner_done=partner_done,
                frozen=frozen,
                can_freeze=not both and _may_freeze(state, this_week),
                can_freeze_next=_may_freeze(state, this_week + WEEK),
                freeze_from=state.frozen_week + FREEZE_EVERY
                if state.frozen_week and not frozen
                else None,
                at_risk=bool(length) and not both and frozen != "this" and is_late(at),
                can_cheer=not partner_done and _mark(streak, user_id, "cheered") != this_week,
            )
        )
    return sorted(shown, key=lambda s: -s.length)


async def invitations(
    db: AsyncSession, storage: Storage, user_id: int
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Those waiting for the answer of this person, and those sent by them."""
    rows = (
        await db.scalars(
            select(Streak)
            .where(
                Streak.status == INVITED,
                or_(Streak.first_id == user_id, Streak.second_id == user_id),
                text(f"NOT ({_APART})"),
            )
            .order_by(Streak.id.desc())
        )
    ).all()
    known = await _people(db, {id_ for s in rows for id_ in (s.first_id, s.second_id)})
    incoming: list[dict[str, object]] = []
    outgoing: list[dict[str, object]] = []
    for row in rows:
        mine = row.first_id == user_id
        face = people.face(known[row.second_id if mine else row.first_id], storage)
        (outgoing if mine else incoming).append({"id": row.id, "person": face})
    return incoming, outgoing


async def friends(db: AsyncSession, storage: Storage, user_id: int) -> list[people.Face]:
    """Whom this person may invite: they follow each other and have no streak yet."""
    found = await db.scalars(
        select(User)
        .where(
            text("""EXISTS (SELECT 1 FROM follow a JOIN follow b
                 ON b.follower_id = a.followee_id AND b.followee_id = a.follower_id
              WHERE a.follower_id = :me AND a.followee_id = "user".id
                AND a.status = 'active' AND b.status = 'active')
              AND NOT EXISTS (SELECT 1 FROM streak s WHERE s.status <> 'ended'
                AND least(s.first_id, s.second_id) = least(:me, "user".id)
                AND greatest(s.first_id, s.second_id) = greatest(:me, "user".id))""").bindparams(
                me=user_id
            )
        )
        .order_by(User.handle)
        .limit(follows.LIST_LIMIT)
    )
    return [people.face(person, storage) for person in found]


async def may_invite(db: AsyncSession, storage: Storage, user_id: int, person_id: int) -> bool:
    return any(face.id == person_id for face in await friends(db, storage, user_id))


async def _seen(
    db: AsyncSession, storage: Storage, person: User, viewer: int | None
) -> people.Face:
    """The name of a closed profile is for its followers; the nickname is for everyone."""
    face = people.face(person, storage)
    if await follows.may_see_closed(db, person, viewer):
        return face
    return replace(face, name=person.handle)


async def flames(
    db: AsyncSession, storage: Storage, user_id: int, viewer_id: int | None
) -> list[Flame]:
    this_week = monday(now())
    streaks = await _active(db, user_id)
    done = await _done(db, streaks, this_week)
    known = await _people(db, {id_ for s in streaks for id_ in (s.first_id, s.second_id)})
    found = []
    for streak in streaks:
        state = counted(streak, done, this_week)
        length = state.length + _both(streak, done, this_week)
        other = streak.second_id if streak.first_id == user_id else streak.first_id
        partner = await _seen(db, storage, known[other], viewer_id)
        found.append(Flame(partner, length, max(state.best, length)))
    return sorted(found, key=lambda flame: -flame.length)


async def badges(
    db: AsyncSession, storage: Storage, user_id: int, viewer_id: int | None
) -> list[dict[str, object]]:
    """The highest badge with each partner."""
    rows = await db.execute(
        select(StreakBadge.partner_id, func.max(StreakBadge.weeks).label("weeks"))
        .where(StreakBadge.user_id == user_id)
        .group_by(StreakBadge.partner_id)
        .order_by(func.max(StreakBadge.weeks).desc(), StreakBadge.partner_id)
    )
    found = rows.all()
    known = await _people(db, {row.partner_id for row in found if row.partner_id})
    return [
        {
            "weeks": row.weeks,
            "partner": await _seen(db, storage, known[row.partner_id], viewer_id)
            if row.partner_id in known
            else None,
        }
        for row in found
    ]


async def exported(db: AsyncSession, user_id: int) -> list[dict[str, object]]:
    rows = (
        await db.scalars(
            select(Streak)
            .where(or_(Streak.first_id == user_id, Streak.second_id == user_id))
            .order_by(Streak.id)
        )
    ).all()
    known = await _people(db, {id_ for s in rows for id_ in (s.first_id, s.second_id)})
    return [
        {
            "with": known[s.second_id if s.first_id == user_id else s.first_id].handle,
            "status": s.status,
            "weeks": s.length,
            "best": s.best,
        }
        for s in rows
    ]
