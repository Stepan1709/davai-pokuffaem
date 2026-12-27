"""Who is on a board and what they do there.

A board is seen by the people on it; an open one also by those who may see what its owner writes.
Nobody is put on a board: an invited person agrees first, and a link asks as well.
"""

import secrets
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Row, delete, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.boards.models import (
    ACTIVE,
    DECLINED,
    INVITED,
    Board,
    BoardMember,
    BoardRecipe,
    BoardVote,
)
from davai_pokuffaem.catalog import search
from davai_pokuffaem.core import notifications
from davai_pokuffaem.core.storage import Storage
from davai_pokuffaem.moderation import filters
from davai_pokuffaem.people import follows, handles, visibility
from davai_pokuffaem.people import service as people
from davai_pokuffaem.recipes.favorites import published
from davai_pokuffaem.recipes.models import Recipe
from davai_pokuffaem.shopping import service as shopping
from davai_pokuffaem.shopping.models import ShoppingRecipe

TITLE_LIMIT = 60
# Boards one person owns, people on a board with those invited, recipes on it.
MAX_BOARDS = 50
MAX_MEMBERS = 30
MAX_RECIPES = 200

OWNER = "owner"
MEMBER = "member"
GUEST = "guest"


class BoardError(Exception):
    """Says to the person why it was not done."""


def _title(value: str) -> str:
    title = " ".join(value.split())
    if not title or len(title) > TITLE_LIMIT or not title.isprintable():
        raise BoardError(f"Назовите доску: до {TITLE_LIMIT} символов, без служебных знаков.")
    # It goes to strangers with an invitation.
    if problems := filters.check({"title": title}):
        raise BoardError(f"Название не подходит: {problems[0].reason}.")
    return title


# --- what is shown


@dataclass
class Short:
    """A board in a list."""

    id: int
    title: str
    count: int
    recipes: int
    open: bool
    owner: people.Face
    own: bool


@dataclass
class Item:
    id: int
    card: search.Card
    votes: int
    voted: bool
    # Told to the people on the board only.
    added_by: people.Face | None
    can_remove: bool


@dataclass
class Shown:
    id: int
    title: str
    open: bool
    role: str
    owner: people.Face
    count: int
    members: list[people.Face]
    items: list[Item]
    # Recipes on the board that this reader may not open.
    unseen: int
    # For the owner alone.
    invited: list[people.Face]
    link: str | None


_LIST = """
SELECT b.id, b.title, b.open, b.owner_id,
       (SELECT count(*) FROM board_member m WHERE m.board_id = b.id AND m.status = 'active')
         AS people,
       (SELECT count(*) FROM board_recipe i WHERE i.board_id = b.id) AS recipes
  FROM board b"""
_MINE = text(
    f"{_LIST} JOIN board_member me ON me.board_id = b.id"
    " WHERE me.user_id = :user AND me.status = :status ORDER BY me.since DESC, b.id DESC"
)
_OPEN_OF = text(
    f"{_LIST} WHERE b.owner_id = :user AND b.open ORDER BY b.created_at DESC, b.id DESC"
)


async def _faces(db: AsyncSession, storage: Storage, ids: set[int]) -> dict[int, people.Face]:
    rows = await db.scalars(select(User).where(User.id.in_(ids)))
    return {user.id: people.face(user, storage) for user in rows}


async def _shorts(
    db: AsyncSession, storage: Storage, viewer_id: int | None, rows: Sequence[Row[Any]]
) -> list[Short]:
    owners = await _faces(db, storage, {row.owner_id for row in rows})
    return [
        Short(
            row.id,
            row.title,
            row.people,
            row.recipes,
            row.open,
            owners[row.owner_id],
            row.owner_id == viewer_id,
        )
        for row in rows
    ]


async def of_member(
    db: AsyncSession, storage: Storage, user_id: int, status: str = ACTIVE
) -> list[Short]:
    rows = (await db.execute(_MINE, {"user": user_id, "status": status})).all()
    return await _shorts(db, storage, user_id, rows)


async def open_of(
    db: AsyncSession, storage: Storage, owner_id: int, viewer_id: int | None
) -> list[Short]:
    """For the profile of the owner; the caller has checked that the profile is open."""
    rows = (await db.execute(_OPEN_OF, {"user": owner_id})).all()
    return await _shorts(db, storage, viewer_id, rows)


async def _status(db: AsyncSession, board_id: int, user_id: int) -> str | None:
    found: str | None = await db.scalar(
        select(BoardMember.status).where(
            BoardMember.board_id == board_id, BoardMember.user_id == user_id
        )
    )
    return found


async def _role(db: AsyncSession, board: Board, viewer: User | None) -> str | None:
    """Nothing for those who may not know that the board is there."""
    if viewer is not None:
        if viewer.id == board.owner_id:
            return OWNER
        status = await _status(db, board.id, viewer.id)
        if status in (ACTIVE, INVITED):
            return MEMBER if status == ACTIVE else INVITED
    owner = await db.get_one(User, board.owner_id)
    shown = (
        board.open
        and not owner.hidden
        and await follows.may_see_closed(db, owner, viewer.id if viewer else None)
    )
    return GUEST if shown else None


async def _people(
    db: AsyncSession, storage: Storage, board: Board, status: str
) -> list[people.Face]:
    rows = await db.scalars(
        select(User)
        .join(BoardMember, BoardMember.user_id == User.id)
        .where(BoardMember.board_id == board.id, BoardMember.status == status)
        .order_by(User.id != board.owner_id, BoardMember.since, User.id)
    )
    return [people.face(user, storage) for user in rows]


async def _count(db: AsyncSession, board_id: int, *statuses: str) -> int:
    return (
        await db.scalar(
            select(func.count()).where(
                BoardMember.board_id == board_id, BoardMember.status.in_(statuses or (ACTIVE,))
            )
        )
        or 0
    )


async def _cards(
    db: AsyncSession, recipe_ids: list[int], viewer_id: int | None
) -> dict[int, search.Card]:
    """The recipes this viewer may see, by their numbers."""
    by_slug: dict[str, search.Card] = {}
    for start in range(0, len(recipe_ids), search.PAGE):
        query = search.Query(
            recipe_ids=tuple(recipe_ids[start : start + search.PAGE]), show_all=True
        )
        by_slug |= {card.slug: card for card in (await search.run(db, query, viewer_id)).cards}
    rows = await db.execute(select(Recipe.id, Recipe.slug).where(Recipe.id.in_(recipe_ids)))
    return {recipe_id: by_slug[slug] for recipe_id, slug in rows if slug in by_slug}


_ITEMS = text("""
SELECT i.id, i.recipe_id, i.added_by, count(v.user_id) AS votes,
       coalesce(bool_or(v.user_id = :viewer), false) AS voted
  FROM board_recipe i LEFT JOIN board_vote v ON v.item_id = i.id
 WHERE i.board_id = :board GROUP BY i.id ORDER BY votes DESC, i.id""")


async def _items(
    db: AsyncSession, storage: Storage, board: Board, viewer: User | None, role: str
) -> tuple[list[Item], int]:
    viewer_id = viewer.id if viewer else None
    rows = (await db.execute(_ITEMS, {"board": board.id, "viewer": viewer_id or 0})).all()
    cards = await _cards(db, [row.recipe_id for row in rows], viewer_id)
    inside = role in (OWNER, MEMBER)
    faces = await _faces(db, storage, {r.added_by for r in rows if r.added_by}) if inside else {}
    items = [
        Item(
            row.id,
            cards[row.recipe_id],
            row.votes,
            row.voted,
            faces.get(row.added_by),
            role == OWNER or (inside and row.added_by == viewer_id),
        )
        for row in rows
        if row.recipe_id in cards
    ]
    return items, len(rows) - len(items)


async def show(
    db: AsyncSession, storage: Storage, board_id: int, viewer: User | None
) -> Shown | None:
    board = await db.get(Board, board_id)
    role = await _role(db, board, viewer) if board is not None else None
    if board is None or role is None:
        return None
    # Before agreeing one knows what the board is called and who asks, no more.
    items, unseen = ([], 0) if role == INVITED else await _items(db, storage, board, viewer, role)
    inside = role in (OWNER, MEMBER)
    return Shown(
        id=board.id,
        title=board.title,
        open=board.open,
        role=role,
        owner=people.face(await db.get_one(User, board.owner_id), storage),
        count=await _count(db, board.id),
        members=await _people(db, storage, board, ACTIVE) if inside else [],
        items=items,
        unseen=unseen,
        invited=await _people(db, storage, board, INVITED) if role == OWNER else [],
        link=board.token if role == OWNER else None,
    )


# --- the owner's part


async def owned(db: AsyncSession, user_id: int, board_id: int) -> Board | None:
    """The board of this owner, locked until the end of the transaction."""
    found: Board | None = await db.scalar(
        select(Board).where(Board.id == board_id, Board.owner_id == user_id).with_for_update()
    )
    return found


async def create(db: AsyncSession, user: User, title: str) -> Board:
    title = _title(title)
    # The row of the person is locked: two boards at once do not pass the limit.
    await db.execute(select(User.id).where(User.id == user.id).with_for_update())
    have = await db.scalar(select(func.count()).where(Board.owner_id == user.id)) or 0
    if have >= MAX_BOARDS:
        raise BoardError(f"Своих досок может быть не больше {MAX_BOARDS}.")
    board = Board(owner_id=user.id, title=title)
    db.add(board)
    await db.flush()
    db.add(BoardMember(board_id=board.id, user_id=user.id, status=ACTIVE))
    await db.flush()
    return board


def rename(board: Board, title: str) -> None:
    board.title = _title(title)


def make_link(board: Board) -> str:
    if board.token is None:
        board.token = secrets.token_urlsafe(16)
    return board.token


async def _room(db: AsyncSession, board: Board) -> None:
    if await _count(db, board.id, ACTIVE, INVITED) >= MAX_MEMBERS:
        raise BoardError(f"На доске может быть не больше {MAX_MEMBERS} человек.")


async def invite(db: AsyncSession, user: User, board: Board, handle: str) -> None:
    person = await db.scalar(
        select(User).where(User.handle == handles.normalize(handle), User.hidden.is_(False))
    )
    if person is None:
        raise BoardError("Такого человека нет.")
    status = await _status(db, board.id, person.id)
    if status == ACTIVE:
        raise BoardError("Этот человек уже на доске.")
    if status == INVITED:
        raise BoardError("Приглашение уже отправлено.")
    if status == DECLINED:
        raise BoardError("Этот человек отказался. Если передумает, сможет войти по ссылке.")
    await _room(db, board)
    db.add(BoardMember(board_id=board.id, user_id=person.id, status=INVITED))
    await notifications.tell(
        db,
        person.id,
        user.id,
        notifications.BOARD_INVITE,
        f"@{user.handle} зовёт вас на доску «{board.title}»: собирайте рецепты вместе.",
        f"/boards/{board.id}",
    )


@dataclass
class Candidate:
    person: people.Face
    # "active", "invited", "declined" or nothing.
    status: str


async def candidates(
    db: AsyncSession, storage: Storage, board: Board, query: str, *, followers: bool
) -> list[Candidate]:
    """People to invite: everyone by a name, or one's own followers, those without a name too."""
    found = await people.search(
        db, storage, query, followers_of=board.owner_id if followers else None
    )
    rows = await db.execute(
        select(BoardMember.user_id, BoardMember.status).where(BoardMember.board_id == board.id)
    )
    statuses = {user_id: status for user_id, status in rows}
    return [Candidate(p, statuses.get(p.id, "")) for p in found if p.id != board.owner_id]


async def exclude(db: AsyncSession, board: Board, handle: str) -> bool:
    """Take a person off, or an invitation back. The link closes, or it would let them in again."""
    person_id = await db.scalar(select(User.id).where(User.handle == handles.normalize(handle)))
    if person_id is None or person_id == board.owner_id:
        return False
    status = await _status(db, board.id, person_id)
    if status not in (ACTIVE, INVITED):
        return False
    await _forget(db, board.id, person_id)
    if status == ACTIVE:
        board.token = None
    return True


async def _forget(db: AsyncSession, board_id: int, user_id: int) -> None:
    """The person goes with their votes; what they added stays."""
    items = select(BoardRecipe.id).where(BoardRecipe.board_id == board_id)
    await db.execute(
        delete(BoardVote).where(BoardVote.user_id == user_id, BoardVote.item_id.in_(items))
    )
    await db.execute(
        delete(BoardMember).where(BoardMember.board_id == board_id, BoardMember.user_id == user_id)
    )


# --- everyone's part


async def answer(db: AsyncSession, user: User, board_id: int, *, accept: bool) -> bool:
    member = await db.scalar(
        select(BoardMember)
        .where(
            BoardMember.board_id == board_id,
            BoardMember.user_id == user.id,
            BoardMember.status == INVITED,
        )
        .with_for_update()
    )
    if member is None:
        return False
    if accept:
        await _joined(db, user, await db.get_one(Board, board_id))
    else:
        member.status = DECLINED
    return True


async def _joined(db: AsyncSession, user: User, board: Board) -> None:
    now = func.now()
    await db.execute(
        insert(BoardMember)
        .values(board_id=board.id, user_id=user.id, status=ACTIVE)
        .on_conflict_do_update(
            index_elements=["board_id", "user_id"], set_={"status": ACTIVE, "since": now}
        )
    )
    await notifications.tell(
        db,
        board.owner_id,
        user.id,
        notifications.BOARD_JOINED,
        f"@{user.handle} теперь на доске «{board.title}».",
        f"/boards/{board.id}",
    )


@dataclass
class Invitation:
    """What the page of a link tells before one agrees."""

    id: int
    title: str
    owner: people.Face
    count: int
    # "guest" while one is not on the board yet.
    role: str


async def _of_token(db: AsyncSession, token: str, *, lock: bool = False) -> Board | None:
    """A person hidden by moderation gathers nobody."""
    query = (
        select(Board)
        .join(User, User.id == Board.owner_id)
        .where(Board.token == token, User.hidden.is_(False))
    )
    found: Board | None = await db.scalar(query.with_for_update(of=Board) if lock else query)
    return found


async def by_link(
    db: AsyncSession, storage: Storage, token: str, viewer: User | None
) -> Invitation | None:
    board = await _of_token(db, token)
    if board is None:
        return None
    status = await _status(db, board.id, viewer.id) if viewer else None
    owner = await db.get_one(User, board.owner_id)
    return Invitation(
        board.id,
        board.title,
        people.face(owner, storage),
        await _count(db, board.id),
        MEMBER if status == ACTIVE else GUEST,
    )


async def join(db: AsyncSession, user: User, token: str) -> int | None:
    board = await _of_token(db, token, lock=True)
    if board is None:
        return None
    status = await _status(db, board.id, user.id)
    if status != ACTIVE:
        if status != INVITED:
            await _room(db, board)
        await _joined(db, user, board)
    return board.id


async def leave(db: AsyncSession, user_id: int, board_id: int) -> bool:
    if await _status(db, board_id, user_id) != ACTIVE:
        return False
    if await db.scalar(select(Board.owner_id).where(Board.id == board_id)) == user_id:
        raise BoardError("Это ваша доска: её можно удалить, но не покинуть.")
    await _forget(db, board_id, user_id)
    return True


async def add(db: AsyncSession, user: User, board_id: int, slug: str) -> bool:
    """False when there is no such board for this person or no such recipe."""
    board = await db.scalar(select(Board).where(Board.id == board_id).with_for_update())
    if board is None or await _status(db, board_id, user.id) != ACTIVE:
        return False
    recipe_id = await published(db, slug, user.id)
    if recipe_id is None:
        return False
    if (await db.get_one(Recipe, recipe_id)).visibility == visibility.HIDDEN:
        raise BoardError("Этот рецепт видите только вы. Откройте его подписчикам или всем.")
    have = set(
        await db.scalars(select(BoardRecipe.recipe_id).where(BoardRecipe.board_id == board_id))
    )
    if recipe_id in have:
        raise BoardError("Этот рецепт уже на доске.")
    if len(have) >= MAX_RECIPES:
        raise BoardError(f"На доске может быть не больше {MAX_RECIPES} рецептов.")
    db.add(BoardRecipe(board_id=board_id, recipe_id=recipe_id, added_by=user.id))
    await db.flush()
    return True


async def _item(db: AsyncSession, user_id: int, board_id: int, item_id: int) -> BoardRecipe | None:
    """An item of this board, for someone who is on it."""
    if await _status(db, board_id, user_id) != ACTIVE:
        return None
    found: BoardRecipe | None = await db.scalar(
        select(BoardRecipe).where(BoardRecipe.id == item_id, BoardRecipe.board_id == board_id)
    )
    return found


async def remove(db: AsyncSession, user_id: int, board_id: int, item_id: int) -> bool:
    item = await _item(db, user_id, board_id, item_id)
    if item is None:
        return False
    owner_id = await db.scalar(select(Board.owner_id).where(Board.id == board_id))
    if user_id not in (owner_id, item.added_by):
        return False
    await db.delete(item)
    await shopping.put_off(db, shopping.Whose(board_id=board_id), item.recipe_id)
    return True


async def vote(db: AsyncSession, user_id: int, board_id: int, item_id: int, *, on: bool) -> bool:
    if await _item(db, user_id, board_id, item_id) is None:
        return False
    if on:
        await db.execute(
            insert(BoardVote).values(item_id=item_id, user_id=user_id).on_conflict_do_nothing()
        )
    else:
        await db.execute(
            delete(BoardVote).where(BoardVote.item_id == item_id, BoardVote.user_id == user_id)
        )
    return True


async def is_member(db: AsyncSession, board_id: int, user_id: int) -> bool:
    return await _status(db, board_id, user_id) == ACTIVE


async def to_collect(db: AsyncSession, board_id: int, user_id: int) -> list[int]:
    """Dishes of the board that are not in its shopping list, of those this person may see."""
    listed = select(ShoppingRecipe.recipe_id).where(ShoppingRecipe.board_id == board_id)
    rows = (
        await db.scalars(
            select(Recipe)
            .join(BoardRecipe, BoardRecipe.recipe_id == Recipe.id)
            .where(
                BoardRecipe.board_id == board_id,
                Recipe.id.not_in(listed),
                Recipe.hidden.is_(False),
                Recipe.published_revision_id.is_not(None),
            )
            .order_by(BoardRecipe.id)
        )
    ).all()
    return [r.id for r in rows if await visibility.can_see(db, r.visibility, r.author_id, user_id)]


@dataclass
class Choice:
    """A board to put a recipe on."""

    id: int
    title: str
    has: bool


async def for_recipe(db: AsyncSession, user_id: int, slug: str) -> list[Choice]:
    rows = await db.execute(
        text(
            "SELECT b.id, b.title, EXISTS (SELECT 1 FROM board_recipe i JOIN recipe r"
            " ON r.id = i.recipe_id WHERE i.board_id = b.id AND r.slug = :slug) AS has"
            " FROM board b JOIN board_member m ON m.board_id = b.id"
            " WHERE m.user_id = :user AND m.status = 'active' ORDER BY m.since DESC, b.id DESC"
        ),
        {"user": user_id, "slug": slug},
    )
    return [Choice(row.id, row.title, row.has) for row in rows]


# --- when an account goes


async def hand_over(db: AsyncSession, user_id: int) -> None:
    """The boards of a leaving owner go to whoever has been on them the longest.

    A board with nobody else on it is deleted together with the account.
    """
    boards = await db.scalars(select(Board).where(Board.owner_id == user_id).with_for_update())
    for board in boards.all():
        heir: int | None = await db.scalar(
            select(BoardMember.user_id)
            .where(
                BoardMember.board_id == board.id,
                BoardMember.status == ACTIVE,
                BoardMember.user_id != user_id,
            )
            .order_by(BoardMember.since, BoardMember.user_id)
            .limit(1)
        )
        if heir is None:
            continue
        board.owner_id = heir
        # What the former owner opened and gave out is for the new one to decide anew.
        board.open, board.token = False, None
        notifications.add(
            db,
            heir,
            f"Доска «{board.title}» теперь ваша: её создатель удалил аккаунт.",
            f"/boards/{board.id}",
        )
    await db.flush()


async def exported(db: AsyncSession, user_id: int) -> list[dict[str, object]]:
    rows = (
        await db.execute(
            select(Board)
            .join(BoardMember, BoardMember.board_id == Board.id)
            .where(BoardMember.user_id == user_id, BoardMember.status == ACTIVE)
            .order_by(Board.id)
        )
    ).scalars()
    found: list[dict[str, object]] = []
    for board in rows.all():
        added = await db.scalars(
            select(Recipe.slug)
            .join(BoardRecipe, BoardRecipe.recipe_id == Recipe.id)
            .where(BoardRecipe.board_id == board.id, BoardRecipe.added_by == user_id)
            .order_by(BoardRecipe.id)
        )
        found.append(
            {
                "title": board.title,
                "owner": board.owner_id == user_id,
                "open": board.open,
                "added": list(added),
            }
        )
    return found
