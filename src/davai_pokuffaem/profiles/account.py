"""What leaves with a user: a download of their data, and the deletion of their account."""

from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts import identities
from davai_pokuffaem.accounts.models import Consent, User
from davai_pokuffaem.awards import service as awards
from davai_pokuffaem.boards import service as boards
from davai_pokuffaem.challenges import service as challenges
from davai_pokuffaem.core.notifications import Notification
from davai_pokuffaem.feedback.models import Feedback
from davai_pokuffaem.goals import service as goals
from davai_pokuffaem.ingredients.models import Ingredient
from davai_pokuffaem.match import service as match
from davai_pokuffaem.plans import service as plans
from davai_pokuffaem.posts.models import Post
from davai_pokuffaem.profiles import service
from davai_pokuffaem.recipes import cooked, favorites, photos
from davai_pokuffaem.recipes.models import (
    OPEN,
    Recipe,
    RecipeIngredient,
    RecipeRevision,
    RecipeStep,
)
from davai_pokuffaem.shopping import service as shopping
from davai_pokuffaem.snaps import service as snaps
from davai_pokuffaem.streaks import service as streaks
from davai_pokuffaem.together import service as together
from davai_pokuffaem.year import service as year


def _when(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


async def export(db: AsyncSession, user: User) -> dict[str, object]:
    """Everything stored about the user, except the password hash."""
    consents = [
        {
            "kind": c.kind,
            "version": c.version,
            "granted_at": _when(c.granted_at),
            "revoked_at": _when(c.revoked_at),
        }
        for c in await db.scalars(
            select(Consent).where(Consent.user_id == user.id).order_by(Consent.id)
        )
    ]
    profile: dict[str, object] | None = None
    data = await service.as_data(db, user.id)
    if data.consent:
        profile = {
            "goal": data.goal or None,
            "diet": data.diet or None,
            "kcal": data.kcal or None,
            "protein": data.protein or None,
            "fat": data.fat or None,
            "carbs": data.carbs or None,
            "allergies": data.allergies,
            "dislikes": data.dislikes.splitlines(),
        }
    recipes = []
    for recipe in await db.scalars(
        select(Recipe).where(Recipe.author_id == user.id).order_by(Recipe.id)
    ):
        revisions = []
        for revision in await db.scalars(
            select(RecipeRevision)
            .where(RecipeRevision.recipe_id == recipe.id)
            .order_by(RecipeRevision.number)
        ):
            ingredients = [
                {
                    "name": name,
                    "quantity": str(line.quantity) if line.quantity is not None else None,
                }
                for line, name in await db.execute(
                    select(RecipeIngredient, Ingredient.name)
                    .join(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)
                    .where(RecipeIngredient.revision_id == revision.id)
                    .order_by(RecipeIngredient.position)
                )
            ]
            steps = list(
                await db.scalars(
                    select(RecipeStep.text)
                    .where(RecipeStep.revision_id == revision.id)
                    .order_by(RecipeStep.position)
                )
            )
            revisions.append(
                {
                    "status": revision.status,
                    "title": revision.title,
                    "description": revision.description,
                    "ingredients": ingredients,
                    "steps": steps,
                }
            )
        recipes.append(
            {
                "title": revisions[-1]["title"] if revisions else "",
                "slug": recipe.slug,
                "revisions": revisions,
            }
        )
    posts = [
        {"text": p.text, "created_at": _when(p.created_at)}
        for p in await db.scalars(select(Post).where(Post.author_id == user.id).order_by(Post.id))
    ]
    notes = [
        {"text": n.text, "created_at": _when(n.created_at)}
        for n in await db.scalars(
            select(Notification).where(Notification.user_id == user.id).order_by(Notification.id)
        )
    ]
    return {
        "account": {
            "email": user.email,
            "created_at": _when(user.created_at),
            "email_confirmed_at": _when(user.email_confirmed_at),
            "role": user.role,
            "handle": user.handle,
            "display_name": user.display_name,
            "bio": user.bio,
            "closed_profile": user.closed,
            "sign_in_methods": await identities.linked(db, user.id),
            "birthday": {"day": user.birth_day, "month": user.birth_month}
            if user.birth_day
            else None,
        },
        "consents": consents,
        "health_profile": profile,
        "recipes": recipes,
        "notifications": notes,
        "posts": posts,
        "favorites": await favorites.slugs(db, user.id),
        "cooked": await cooked.exported(db, user.id),
        "taste": await match.exported(db, user.id),
        "cooked_photos": await snaps.exported(db, user.id),
        "plan": await plans.exported(db, user.id),
        "shopping": await shopping.exported(db, shopping.Whose(user.id)),
        "challenges": await challenges.exported(db, user.id),
        "awards": await awards.exported(db, user.id),
        "streaks": await streaks.exported(db, user.id),
        "cooking_together": await together.exported(db, user.id),
        "year_goals": await goals.exported(db, user.id),
        "shared_years": await year.exported(db, user.id),
        "boards": await boards.exported(db, user.id),
        "feedback": [
            {"text": text, "created_at": _when(created)}
            for text, created in await db.execute(
                select(Feedback.text, Feedback.created_at)
                .where(Feedback.user_id == user.id)
                .order_by(Feedback.id)
            )
        ],
    }


async def delete_account(db: AsyncSession, user_id: int) -> set[str]:
    """Delete the user and what only they could see. Published recipes stay without an author.

    Returns the photo keys that may now be unused, for the caller to clean up in the storage.
    """
    await boards.hand_over(db, user_id)
    own = select(Recipe.id).where(Recipe.author_id == user_id)
    # Drafts and texts waiting for a decision are personal until published.
    unpublished = select(RecipeRevision.id).where(
        RecipeRevision.recipe_id.in_(own),
        RecipeRevision.status.in_(OPEN),
    )
    keys: set[str] = set()
    for revision_id in await db.scalars(unpublished):
        keys |= await photos.keys_of(db, revision_id)
    await db.execute(delete(RecipeRevision).where(RecipeRevision.id.in_(unpublished)))
    await db.execute(
        delete(Recipe).where(Recipe.author_id == user_id, Recipe.published_revision_id.is_(None))
    )
    await db.execute(delete(User).where(User.id == user_id))
    await db.commit()
    return keys
