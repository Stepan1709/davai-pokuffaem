"""Who may see a recipe: everyone, the author's followers, or the author alone."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.people.models import ACTIVE, Follow

PUBLIC = "public"
FOLLOWERS = "followers"
HIDDEN = "hidden"
CHOICES = {PUBLIC: "всем", FOLLOWERS: "только подписчикам", HIDDEN: "никому, только мне"}


def visible_sql(recipe: str = "r", viewer: str = ":viewer") -> str:
    """A condition for SQL text: the recipe `recipe` is seen by the user bound as `viewer`.

    The author sees their hidden recipes only in their own lists, so here they are left out.
    Both names are written by the code, never taken from a request.
    """
    return (
        f"({recipe}.visibility = 'public' OR ({recipe}.visibility = 'followers'"  # noqa: S608
        f" AND CAST({viewer} AS integer) IS NOT NULL"
        f" AND ({recipe}.author_id = {viewer} OR EXISTS (SELECT 1 FROM follow vf"
        f" WHERE vf.follower_id = {viewer} AND vf.followee_id = {recipe}.author_id"
        f" AND vf.status = 'active'))))"
    )


async def follows(db: AsyncSession, follower_id: int, followee_id: int | None) -> bool:
    if followee_id is None:
        return False
    found = await db.scalar(
        select(Follow.status).where(
            Follow.follower_id == follower_id, Follow.followee_id == followee_id
        )
    )
    return found == ACTIVE


async def can_see(
    db: AsyncSession, visibility: str, author_id: int | None, viewer_id: int | None
) -> bool:
    """Whether a page of a recipe opens for this viewer."""
    if visibility == PUBLIC:
        return True
    if viewer_id is None:
        return False
    if viewer_id == author_id:
        return True
    return visibility == FOLLOWERS and await follows(db, viewer_id, author_id)
