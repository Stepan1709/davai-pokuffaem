"""The catalog page: search, filters, sorting and the next page."""

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from davai_pokuffaem.accounts.dependencies import viewing_user
from davai_pokuffaem.accounts.models import User
from davai_pokuffaem.catalog import search
from davai_pokuffaem.core import cache
from davai_pokuffaem.core.db import get_db
from davai_pokuffaem.match import service as match
from davai_pokuffaem.people import follows
from davai_pokuffaem.profiles import service as profiles
from davai_pokuffaem.recipes import service as recipes
from davai_pokuffaem.recipes import variants
from davai_pokuffaem.web.pages import render

router = APIRouter()
Db = Annotated[AsyncSession, Depends(get_db)]

_NUMBER = re.compile(r"[0-9]{1,5}")
_CODE = re.compile(r"[a-z0-9_-]{1,40}")
RANGES = ("kcal", "protein", "fat", "carbs")


def _number(value: str) -> int | None:
    return int(value) if _NUMBER.fullmatch(value.strip()) else None


def _code(value: str) -> str:
    return value if _CODE.fullmatch(value) else ""


def _read(request: Request) -> search.Query:
    get = request.query_params.get

    def text(key: str, limit: int = 200) -> str:
        return (get(key) or "")[:limit]

    page = _number(text("page", 5))
    return search.Query(
        q=text("q"),
        cuisine=_code(text("cuisine")),
        dish_type=_code(text("dish_type")),
        difficulty=_code(text("difficulty")),
        sporty=get("sporty") == "1",
        max_minutes=_number(text("max_minutes", 6)),
        ranges={
            f"{key}_{edge}": _number(text(f"{key}_{edge}", 6))
            for key in RANGES
            for edge in ("min", "max")
        },
        exclude=text("exclude", 500),
        diet=_code(text("diet")),
        without=_code(text("without")),
        have=text("have", 500),
        sort=text("sort", 12),
        cursor=text("cursor", 30),
        page=page or 1,
        show_all=get("all") == "1",
    )


def _link(request: Request, **extra: object) -> str:
    kept = {
        key: value
        for key, value in request.query_params.items()
        if value and key not in ("cursor", "page")
    }
    return "/catalog?" + urlencode(kept | {k: str(v) for k, v in extra.items()})


@dataclass
class Listing:
    """What the catalog page shows, apart from the form itself."""

    found: search.Result
    cuisines: dict[str, str]
    dish_types: dict[str, str]
    diets: dict[str, str]


_LISTING = cache.adapter(Listing)


async def _listing(
    db: AsyncSession,
    query: search.Query,
    user_id: int | None,
    percents: dict[int, int] | None = None,
) -> Listing:
    found = await search.run(db, query, user_id, percents)
    options = await recipes.choices(db)
    return Listing(
        found, options.names("cuisine"), options.names("dish_type"), await profiles.diets(db)
    )


async def _cached_listing(
    request: Request, db: AsyncSession, query: search.Query, user_id: int | None
) -> Listing:
    """Shared between visitors only when nothing personal shapes the answer."""
    if user_id is not None and query.sort == "match":
        suits = await match.of_all(db, request.app.state.cache, user_id)
        return await _listing(db, query, user_id, suits)
    # Names of products may be ones only that user sees, and the directory that resolves them
    # changes often: such answers are not kept at all.
    if (
        query.have
        or query.exclude
        or (user_id and await profiles.exclusions(db, user_id))
        # Recipes for followers differ from one reader to another.
        or (user_id and await follows.follows_anyone(db, user_id))
    ):
        return await _listing(db, query, user_id)
    asked = json.dumps(asdict(query), sort_keys=True, ensure_ascii=False)
    versions = await cache.versions(db)
    key = (
        f"catalog:{versions[cache.LISTS]}.{versions[cache.DIRECTORY]}:"
        f"{hashlib.sha256(asked.encode()).hexdigest()}"
    )
    return await cache.cached(
        request.app.state.cache, _LISTING, key, lambda: _listing(db, query, None)
    )


@router.get("/catalog")
async def catalog(
    request: Request, db: Db, viewer: Annotated[User | None, Depends(viewing_user)]
) -> Response:
    query = _read(request)
    user_id = viewer.id if viewer is not None else None
    listing = await _cached_listing(request, db, query, user_id)
    found = listing.found
    await match.mark(db, request.app.state.cache, user_id, found.cards)
    next_url = ""
    if found.next_cursor:
        next_url = _link(request, cursor=found.next_cursor, sort=found.sort)
    elif found.next_page:
        next_url = _link(request, page=found.next_page)
    context: dict[str, object] = {
        "query": query,
        "found": found,
        "next_url": next_url,
        "cuisines": listing.cuisines,
        "dish_types": listing.dish_types,
        "difficulties": recipes.DIFFICULTIES,
        "kinds": variants.KINDS,
        "diets": listing.diets,
        "show_all_link": _link(request, all="1") if found.personal else "",
        "signed_in": viewer is not None,
        # So many marks are missing before the site can tell what suits this person.
        "taste_left": await match.missing(db, request.app.state.cache, user_id),
    }
    # What suits a person is personal, such a page must not be kept by a shared cache.
    headers = {"Cache-Control": "private, no-store"} if viewer is not None else None
    return await render(request, "catalog.html", context, headers=headers)
