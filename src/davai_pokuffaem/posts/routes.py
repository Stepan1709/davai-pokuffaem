"""Pages of posts: one post, the form of a new one, its editing and removal, reports."""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse, RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import FormData, UploadFile

from davai_pokuffaem.accounts.dependencies import current_user, require_confirmed
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.challenges import service as challenges
from davai_pokuffaem.core import site_settings
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.core.limits import Rule, enforce_set
from davai_pokuffaem.core.storage import StorageError
from davai_pokuffaem.moderation import reports
from davai_pokuffaem.moderation.routes import file_report
from davai_pokuffaem.posts import service
from davai_pokuffaem.posts.models import Post
from davai_pokuffaem.recipes import photos
from davai_pokuffaem.talk import routes as talk_routes
from davai_pokuffaem.talk import service as talk
from davai_pokuffaem.web.pages import render

router = APIRouter()
WRITING = Rule("post-user", site_settings.POSTS_PER_USER, window_seconds=60 * 60)

Db = Annotated[AsyncSession, Depends(get_db)]
Viewer = Annotated[User | None, Depends(current_user)]
Confirmed = Annotated[User, Depends(require_confirmed)]
PRIVATE = {"Cache-Control": "private, no-store"}


def _draft(form: FormData) -> service.Draft:
    return service.Draft(
        text=str(form.get("text", "")),
        recipes=[str(value) for value in form.getlist("recipe") if str(value).strip()],
        comments_enabled="comments_enabled" in form,
    )


async def _form_page(
    request: Request,
    db: AsyncSession,
    user: User,
    draft: service.Draft,
    errors: dict[str, str],
    post_id: int | None = None,
    status_code: int = 200,
) -> Response:
    # The blocks of the chosen recipes that are there to show, in the order chosen.
    recipes = []
    for slug in service.slugs_of(draft)[: service.MAX_RECIPES]:
        found = await service.recipe_by_slug(db, slug, user.id)
        if found is not None:
            blocks = await service.attached(db, request.app.state.storage, {found.id}, user.id)
            if found.id in blocks:
                recipes.append(blocks[found.id])
    context: dict[str, object] = {
        "values": draft,
        "errors": errors,
        "recipes": recipes,
        "max_recipes": service.MAX_RECIPES,
        "post_id": post_id,
        "max_photos": service.MAX_PHOTOS,
    }
    return await render(request, "posts/form.html", context, status_code, PRIVATE)


@router.get("/posts/recipes")
async def find_recipes(request: Request, db: Db, user: Confirmed, q: str = "") -> Response:
    """Recipes to attach to a post, found by title, for the window of the post form."""
    found = await service.find_recipes(db, request.app.state.storage, q, user.id)
    recipes = [asdict(item.recipe) | {"author": item.author} for item in found]
    return JSONResponse({"recipes": recipes}, headers=PRIVATE)


@router.get("/posts/new")
async def new_page(request: Request, db: Db, user: Confirmed, recipe: str = "") -> Response:
    draft = service.Draft(recipes=[recipe] if recipe else [])
    return await _form_page(request, db, user, draft, {})


@router.post("/posts", dependencies=[Depends(verify_csrf)])
async def create(request: Request, db: Db, user: Confirmed) -> Response:
    await enforce_set(request.app.state.redis, db, WRITING, str(user.id))
    form = await request.form()
    draft = _draft(form)
    files = [f for f in form.getlist("photo") if isinstance(f, UploadFile) and f.filename]
    data = [await f.read(photos.MAX_BYTES + 1) for f in files[: service.MAX_PHOTOS + 1]]
    try:
        post_id = await service.create(db, request.app.state.storage, user, draft, data)
    # Nothing is written before these checks, so there is nothing to undo.
    except service.PostError as error:
        return await _form_page(request, db, user, draft, error.errors, None, 422)
    except StorageError:
        problem = {"photos": "Не удалось сохранить фото, попробуйте позже."}
        return await _form_page(request, db, user, draft, problem, None, 503)
    await challenges.refresh(db, user.id)
    return RedirectResponse(f"/p/{post_id}", status.HTTP_303_SEE_OTHER)


async def _post(db: AsyncSession, post_id: int) -> tuple[Post, User]:
    post = await db.get(Post, post_id)
    author = await db.get(User, post.author_id) if post else None
    if post is None or author is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return post, author


async def _own(db: AsyncSession, post_id: int, user: User) -> Post:
    post, _ = await _post(db, post_id)
    if post.author_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return post


@router.get("/p/{post_id}")
async def page(request: Request, db: Db, viewer: Viewer, post_id: int) -> Response:
    post, author = await _post(db, post_id)
    viewer_id = viewer.id if viewer else None
    if viewer_id != author.id and not await service.may_see(db, post, author, viewer_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    [shown] = await service.shown(
        db, request.app.state.storage, request.app.state.avatars, [(post, author)], viewer_id
    )
    can_report = await reports.may_report(db, viewer, reports.POST, post.id, author.id)
    target = await talk.post(db, post.id, viewer_id)
    context: dict[str, object] = {
        "talk": await talk_routes.talk_of(request, db, target, viewer) if target else None,
        "comment_reasons": reports.reasons_for(reports.COMMENT),
        "post": shown,
        "hidden": post.hidden,
        "can_report": can_report,
        "report_reasons": reports.reasons_for(reports.POST) if can_report else {},
        "reported": "reported" in request.query_params,
    }
    return await render(request, "posts/page.html", context, headers=PRIVATE)


@router.get("/p/{post_id}/edit")
async def edit_page(request: Request, db: Db, user: Confirmed, post_id: int) -> Response:
    post = await _own(db, post_id, user)
    chosen = (await service.recipes_of(db, [post.id])).get(post.id, [])
    blocks = await service.attached(db, request.app.state.storage, set(chosen), user.id)
    slugs = [blocks[i].slug for i in chosen if i in blocks]
    draft = service.Draft(post.text, slugs, post.comments_enabled)
    return await _form_page(request, db, user, draft, {}, post.id)


@router.post("/p/{post_id}/edit", dependencies=[Depends(verify_csrf)])
async def edit(request: Request, db: Db, user: Confirmed, post_id: int) -> Response:
    post = await _own(db, post_id, user)
    draft = _draft(await request.form())
    try:
        await service.edit(db, user, post, draft)
    except service.PostError as error:
        return await _form_page(request, db, user, draft, error.errors, post_id, 422)
    await challenges.refresh(db, user.id)
    return RedirectResponse(f"/p/{post_id}", status.HTTP_303_SEE_OTHER)


@router.post("/p/{post_id}/delete", dependencies=[Depends(verify_csrf)])
async def delete(request: Request, db: Db, user: Confirmed, post_id: int) -> Response:
    post = await _own(db, post_id, user)
    await service.remove(db, request.app.state.storage, post)
    await challenges.refresh(db, user.id)
    return RedirectResponse(f"/u/{user.handle}", status.HTTP_303_SEE_OTHER)


@router.post("/p/{post_id}/report", dependencies=[Depends(verify_csrf)])
async def report(request: Request, db: Db, user: Confirmed, post_id: int) -> Response:
    post, author = await _post(db, post_id)
    if not await service.may_see(db, post, author, user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    await file_report(request, db, user, reports.POST, post_id)
    return RedirectResponse(f"/p/{post_id}?reported=1", status.HTTP_303_SEE_OTHER)
