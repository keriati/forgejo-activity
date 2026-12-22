import json
import sys
import threading
import urllib.error
from collections.abc import Iterator
from email.message import Message
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from forgejo_activity.api import PAGE_SIZE, ForgejoApi, command_fetch, http_fetch
from forgejo_activity.errors import ActivityError


def http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("https://git.home.test/secret", code, "", Message(), None)


class Flaky:
    """Raises the given errors first, then answers."""

    def __init__(self, *errors: Exception) -> None:
        self.errors = list(errors)
        self.calls = 0

    def __call__(self, path: str) -> bytes:
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return b'{"path": "' + path.encode() + b'"}'


def test_retries_temporary_failures() -> None:
    pauses: list[float] = []
    fetch = Flaky(http_error(502), TimeoutError())
    assert ForgejoApi(fetch, pauses.append).get("version") == {"path": "version"}
    assert pauses == [1, 2]


@pytest.mark.parametrize(("code", "calls"), [(404, 1), (429, 3), (500, 3)])
def test_gives_up_without_naming_the_path(code: int, calls: int) -> None:
    fetch = Flaky(*(http_error(code) for _ in range(3)))
    with pytest.raises(ActivityError, match=str(code)) as caught:
        ForgejoApi(fetch, lambda _: None).get("repos/me/secret")
    assert fetch.calls == calls
    assert "secret" not in str(caught.value)


def test_follows_pages() -> None:
    everything = list(range(PAGE_SIZE + 3))
    asked = []

    def fetch(path: str) -> bytes:
        asked.append(path)
        page = int(path.rpartition("=")[2])
        return json.dumps({"data": everything[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]}).encode()

    assert list(ForgejoApi(fetch).pages("search?q=x", "data")) == everything
    assert asked == ["search?q=x&limit=50&page=1", "search?q=x&limit=50&page=2"]


def test_an_empty_page_may_be_null() -> None:
    assert list(ForgejoApi(lambda _: b"null").pages("commits")) == []


def test_runs_a_command() -> None:
    fetch = command_fetch([sys.executable, "-c", "import sys; print(sys.argv[1])"])
    assert fetch("version").strip() == b"version"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200)
        self.end_headers()
        self.wfile.write(f"{self.path} {self.headers['Authorization']}".encode())

    def log_message(self, format: str, *args: object) -> None:
        """Stay quiet."""


@pytest.fixture
def server() -> Iterator[str]:
    with HTTPServer(("127.0.0.1", 0), Handler) as running:
        threading.Thread(target=running.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{running.server_port}"
        running.shutdown()


def test_sends_the_token(server: str) -> None:
    assert http_fetch(server, "abc")("version") == b"/api/v1/version token abc"


def test_accepts_only_http() -> None:
    with pytest.raises(ActivityError, match="https"):
        http_fetch("file:///etc", "abc")
