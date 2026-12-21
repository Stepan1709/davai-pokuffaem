"""A small client for the servers of sign-in providers. Standard library only."""

import asyncio
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Protocol

TIMEOUT_SECONDS = 10
MAX_BYTES = 256 * 1024


class HttpError(Exception):
    """The server did not answer, answered with an error, or answered with something odd."""


class Http(Protocol):
    async def post_form(
        self, url: str, data: dict[str, str], headers: dict[str, str] | None = None
    ) -> dict[str, object]: ...

    async def get_json(
        self, url: str, headers: dict[str, str] | None = None
    ) -> dict[str, object]: ...


def _fetch(request: urllib.request.Request) -> dict[str, object]:
    if urllib.parse.urlparse(request.full_url).scheme != "https":
        raise HttpError("only https")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
            body = response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as error:
        # Providers explain a refused code in the body; the caller reads it.
        body = error.read(MAX_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise HttpError(type(error).__name__) from error
    try:
        answer = json.loads(body[:MAX_BYTES])
    except ValueError as error:
        raise HttpError("not json") from error
    if not isinstance(answer, dict):
        raise HttpError("not an object")
    return answer


class UrllibHttp:
    async def post_form(
        self, url: str, data: dict[str, str], headers: dict[str, str] | None = None
    ) -> dict[str, object]:
        request = urllib.request.Request(  # noqa: S310 - https is checked in _fetch
            url,
            data=urllib.parse.urlencode(data).encode(),
            headers={"Content-Type": "application/x-www-form-urlencoded", **(headers or {})},
            method="POST",
        )
        return await asyncio.to_thread(_fetch, request)

    async def get_json(self, url: str, headers: dict[str, str] | None = None) -> dict[str, object]:
        request = urllib.request.Request(url, headers=headers or {}, method="GET")  # noqa: S310
        return await asyncio.to_thread(_fetch, request)
