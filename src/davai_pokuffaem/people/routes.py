"""Pages of people: a profile, the settings of one's own and the search for people."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import UploadFile

from davai_pokuffaem.accounts import limits
from davai_pokuffaem.accounts.dependencies import current_user, require_confirmed, require_user
from davai_pokuffaem.accounts.models import DEFAULT_AVATARS, User
from davai_pokuffaem.awards import service as awards
from davai_pokuffaem.boards import service as boards
from davai_pokuffaem.catalog import search
from davai_pokuffaem.challenges import service as challenges
from davai_pokuffaem.core import site_settings
from davai_pokuffaem.core.csrf import verify_csrf
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.core.limits import Rule, enforce_set
from davai_pokuffaem.core.storage import StorageError
from davai_pokuffaem.goals import service as goals
from davai_pokuffaem.match import service as match
from davai_pokuffaem.moderation import reports
from davai_pokuffaem.moderation.routes import file_report
from davai_pokuffaem.people import avatars, follows, service
from davai_pokuffaem.posts import service as posts
from davai_pokuffaem.recipes import cooked
from davai_pokuffaem.recipes.photos import PhotoError
from davai_pokuffaem.streaks import service as streaks
from davai_pokuffaem.together import service as together
from davai_pokuffaem.top import service as top
from davai_pokuffaem.web.pages import render

router = APIRouter()
PICTURES = Rule("avatar-user", site_settings.AVATARS_PER_USER, window_seconds=60 * 60)

Db = Annotated[AsyncSession, Depends(get_db)]
Viewer = Annotated[User | None, Depends(current_user)]
SignedIn = Annotated[User, Depends(require_user)]
Confirmed = Annotated[User, Depends(require_confirmed)]
PRIVATE = {"Cache-Control": "private, no-store"}


async def _person(db: AsyncSession, handle: str) -> User:
    person = await service.by_handle(db, handle)
    if person is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return person


@router.get("/u/{handle}")
async def profile(request: Request, db: Db, viewer: Viewer, handle: str) -> Response:
    person = await _person(db, handle)
    viewer_id = viewer.id if viewer else None
    storage = request.app.state.avatars
    shown_to_viewer = await follows.may_see_closed(db, person, viewer_id)
    can_report = not person.hidden and await reports.may_report(
        db, viewer, reports.PROFILE, person.id, person.id
    )
    # First: it gives what the owner has reached by now.
    progress = await awards.progress(db, person.id) if viewer_id == person.id else []
    result = await search.run(
        db,
        search.Query(
            author_id=person.id, show_all=True, cursor=request.query_params.get("cursor", "")
        ),
        viewer.id if viewer else None,
    )
    await match.mark(db, request.app.state.cache, viewer_id, result.cards)
    # One's own with the plan; to others only how many of how many, and to those who may see it.
    own_goals = await goals.mine(db, person.id) if viewer_id == person.id else []
    goal, goals_reached = None, []
    if viewer_id == person.id:
        goals_reached = await goals.reached(db, person.id)
    elif shown_to_viewer and not person.hidden:
        goal, goals_reached = await goals.of_person(db, person.id)
    # Liked dishes, for others only when the person shows them.
    shared = await top.sharing(db, person.id)
    may_look = shown_to_viewer and not person.hidden
    tops = (
        await top.tops(db, person.id, viewer_id, whole=False)
        if viewer_id == person.id or (shared.top and may_look)
        else []
    )
    context: dict[str, object] = {
        "tops": tops,
        "top_shown": shared.top,
        "alike": await top.alike(db, request.app.state.cache, viewer_id, person.id)
        if viewer_id and may_look
        else None,
        "own_goals": own_goals,
        "goal": goal,
        "goals_reached": goals_reached,
        "goal_year": goals.year_to_set(),
        "person": service.face(person, storage),
        "bio": "" if person.hidden else person.bio or "",
        "hidden": person.hidden,
        "closed": person.closed,
        "recipe_count": await service.recipe_count(db, person.id),
        "cards": result.cards,
        "next_cursor": result.next_cursor,
        "own": viewer_id == person.id,
        "counts": await follows.counts(db, person.id),
        "follow": await follows.status(db, viewer_id, person.id) if viewer_id else follows.NONE,
        "open": shown_to_viewer,
        "awards": [] if person.hidden else await awards.earned(db, person.id),
        "progress": progress,
        "cooking_streak": None
        if person.hidden
        else await streaks.cooking(db, person.id, own=viewer_id == person.id),
        "visits": await streaks.visits(db, person.id) if viewer_id == person.id else None,
        "streaks": []
        if person.hidden
        else await together.flames(db, storage, person.id, viewer_id),
        "streak_badges": []
        if person.hidden
        else await together.badges(db, storage, person.id, viewer_id),
        "may_invite": viewer is not None
        and viewer.email_confirmed_at is not None
        and viewer.id != person.id
        and await together.may_invite(db, storage, viewer.id, person.id),
        "badges": [] if person.hidden else await challenges.badges(db, person.id),
        "cooking": await cooked.cooking(db, person.id, viewer_id)
        if shown_to_viewer and not person.hidden
        else None,
        "posts": await posts.shown(
            db,
            request.app.state.storage,
            storage,
            await posts.of_author(db, person) if shown_to_viewer and not person.hidden else [],
            viewer_id,
        ),
        "boards": await boards.open_of(db, storage, person.id, viewer_id)
        if shown_to_viewer and not person.hidden
        else [],
        "can_report": can_report,
        "report_reasons": reports.reasons_for(reports.PROFILE) if can_report else {},
        "post_reasons": reports.reasons_for(reports.POST),
        "reported": "reported" in request.query_params,
    }
    return await render(request, "person.html", context, headers=PRIVATE)


@router.post("/u/{handle}/report", dependencies=[Depends(verify_csrf)])
async def report(request: Request, db: Db, user: Confirmed, handle: str) -> Response:
    person = await _person(db, handle)
    await file_report(request, db, user, reports.PROFILE, person.id)
    return RedirectResponse(f"/u/{person.handle}?reported=1", status.HTTP_303_SEE_OTHER)


@router.post("/u/{handle}/follow", dependencies=[Depends(limits.following)])
async def follow(db: Db, user: Confirmed, handle: str) -> Response:
    person = await _person(db, handle)
    await follows.follow(db, user, person)
    return RedirectResponse(f"/u/{person.handle}", status.HTTP_303_SEE_OTHER)


@router.post("/u/{handle}/unfollow", dependencies=[Depends(verify_csrf)])
async def unfollow(db: Db, user: SignedIn, handle: str) -> Response:
    person = await _person(db, handle)
    await follows.unfollow(db, user.id, person.id)
    return RedirectResponse(f"/u/{person.handle}", status.HTTP_303_SEE_OTHER)


async def _list(
    request: Request, db: AsyncSession, viewer: User | None, handle: str, which: str
) -> Response:
    person = await _person(db, handle)
    storage = request.app.state.avatars
    shown = await follows.may_see_closed(db, person, viewer.id if viewer else None)
    load = follows.followers if which == "followers" else follows.following
    context: dict[str, object] = {
        "person": service.face(person, storage),
        "which": which,
        "open": shown,
        "people": await load(db, storage, person.id) if shown else [],
        "own": viewer is not None and viewer.id == person.id,
    }
    return await render(request, "follows.html", context, headers=PRIVATE)


@router.get("/u/{handle}/followers")
async def followers(request: Request, db: Db, viewer: Viewer, handle: str) -> Response:
    return await _list(request, db, viewer, handle, "followers")


@router.get("/u/{handle}/following")
async def following(request: Request, db: Db, viewer: Viewer, handle: str) -> Response:
    return await _list(request, db, viewer, handle, "following")


@router.post("/my/followers/{handle}/remove", dependencies=[Depends(verify_csrf)])
async def remove_follower(db: Db, user: SignedIn, handle: str) -> Response:
    person = await _person(db, handle)
    await follows.remove_follower(db, user.id, person.id)
    return RedirectResponse(f"/u/{user.handle}/followers", status.HTTP_303_SEE_OTHER)


@router.get("/my/requests")
async def requests_page(request: Request, db: Db, user: SignedIn) -> Response:
    found = await follows.requests(db, request.app.state.avatars, user.id)
    return await render(request, "requests.html", {"people": found}, headers=PRIVATE)


@router.post("/my/requests/{handle}/{choice}", dependencies=[Depends(verify_csrf)])
async def answer_request(db: Db, user: SignedIn, handle: str, choice: str) -> Response:
    if choice not in ("accept", "decline"):
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    person = await _person(db, handle)
    await follows.answer(db, user, person, accept=choice == "accept")
    return RedirectResponse("/my/requests", status.HTTP_303_SEE_OTHER)


@router.get("/people")
async def people(request: Request, db: Db, viewer: Viewer, q: str = "") -> Response:
    storage = request.app.state.avatars
    found = await service.search(db, storage, q)
    # Before a search the page is not empty: it suggests whom to read.
    hints = (
        []
        if q.strip()
        else await service.suggested(
            db, storage, request.app.state.cache, viewer.id if viewer else None
        )
    )
    context: dict[str, object] = {"q": q, "people": found, "suggested": hints}
    return await render(request, "people.html", context, headers=PRIVATE)


async def _settings_page(
    request: Request,
    user: User,
    values: service.ProfileForm,
    errors: dict[str, str],
    status_code: int = 200,
) -> Response:
    context: dict[str, object] = {
        "values": values,
        "errors": errors,
        "face": service.face(user, request.app.state.avatars),
        "pictures": DEFAULT_AVATARS,
        "saved": "saved" in request.query_params,
    }
    return await render(request, "settings.html", context, status_code, PRIVATE)


@router.get("/settings")
async def settings_page(request: Request, user: SignedIn) -> Response:
    return await _settings_page(request, user, service.form_of(user), {})


@router.post("/settings", dependencies=[Depends(verify_csrf)])
async def save_settings(request: Request, db: Db, user: SignedIn) -> Response:
    form = await request.form()
    values = service.ProfileForm(
        handle=str(form.get("handle", "")),
        display_name=str(form.get("display_name", "")),
        bio=str(form.get("bio", "")),
        closed="closed" in form,
        default_avatar=str(form.get("default_avatar", "")),
    )
    try:
        await service.save(db, user, values)
    except service.ProfileError as error:
        # Nothing was changed: the form is checked before the account is touched.
        return await _settings_page(request, user, values, error.errors, 422)
    return RedirectResponse("/settings?saved=1", status.HTTP_303_SEE_OTHER)


@router.post("/settings/avatar", dependencies=[Depends(verify_csrf)])
async def upload_avatar(request: Request, db: Db, user: SignedIn) -> Response:
    await enforce_set(request.app.state.redis, db, PICTURES, str(user.id))
    form = await request.form()
    upload = form.get("avatar")
    if not isinstance(upload, UploadFile) or not upload.filename:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Выберите картинку.")
    data = await upload.read(avatars.MAX_BYTES + 1)
    try:
        await service.set_avatar(db, request.app.state.avatars, user, data)
    except PhotoError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from None
    except StorageError:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Не удалось сохранить картинку, попробуйте позже."
        ) from None
    return RedirectResponse("/settings?saved=1", status.HTTP_303_SEE_OTHER)


@router.post("/settings/avatar/delete", dependencies=[Depends(verify_csrf)])
async def delete_avatar(request: Request, db: Db, user: SignedIn) -> Response:
    await service.drop_avatar(db, request.app.state.avatars, user)
    return RedirectResponse("/settings?saved=1", status.HTTP_303_SEE_OTHER)
