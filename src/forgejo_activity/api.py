"""Read-only access to the Forgejo API."""

from __future__ import annotations

import json
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator, Sequence
from typing import Any, Protocol

from .errors import ActivityError

PAGE_SIZE = 50
ATTEMPTS = 3
TIMEOUT = 60
TOO_MANY_REQUESTS = 429

Fetch = Callable[[str], bytes]


class Api(Protocol):
    """What the rest of the program needs from the API."""

    def get(self, path: str) -> Any:
        """Return the decoded answer for a path below /api/v1/."""

    def pages(self, path: str, key: str | None = None) -> Iterator[Any]:
        """Yield the items of every page, taken from `key` if the page is an object."""


def http_fetch(url: str, token: str) -> Fetch:
    """Fetch over HTTP with an access token."""
    if not url.startswith(("https://", "http://")):
        raise ActivityError("FORGEJO_URL must start with https:// or http://")

    def fetch(path: str) -> bytes:
        headers = {"Authorization": f"token {token}", "Accept": "application/json"}
        request = urllib.request.Request(f"{url}/api/v1/{path}", headers=headers)  # noqa: S310 - scheme checked above
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:  # noqa: S310
            body: bytes = response.read()
            return body

    return fetch


def command_fetch(command: Sequence[str]) -> Fetch:
    """Fetch through a signed-in command line client that takes the path as its last argument."""

    def fetch(path: str) -> bytes:
        return subprocess.run([*command, path], check=True, capture_output=True, timeout=TIMEOUT).stdout

    return fetch


def _is_permanent(error: Exception) -> bool:
    return isinstance(error, urllib.error.HTTPError) and error.code < 500 and error.code != TOO_MANY_REQUESTS


class ForgejoApi:
    """Decodes answers, follows pages and retries temporary failures."""

    def __init__(self, fetch: Fetch, pause: Callable[[float], None] = time.sleep) -> None:
        self._fetch = fetch
        self._pause = pause

    def get(self, path: str) -> Any:
        """Return the decoded answer for a path below /api/v1/."""
        reason = ""
        for attempt in range(1, ATTEMPTS + 1):
            try:
                return json.loads(self._fetch(path))
            except (OSError, subprocess.SubprocessError, ValueError) as error:
                reason = str(getattr(error, "code", type(error).__name__))
                if _is_permanent(error):
                    break
                if attempt < ATTEMPTS:
                    self._pause(attempt)
        # The path names a repository, so it stays out of the message.
        raise ActivityError(f"API request failed: {reason}")

    def pages(self, path: str, key: str | None = None) -> Iterator[Any]:
        """Yield the items of every page, taken from `key` if the page is an object."""
        separator = "&" if "?" in path else "?"
        page = 0
        items: list[Any] = [None] * PAGE_SIZE
        while len(items) == PAGE_SIZE:
            page += 1
            body = self.get(f"{path}{separator}limit={PAGE_SIZE}&page={page}")
            items = (body[key] if key else body) or []
            yield from items
