"""Test doubles and builders."""

import re
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

ENV = {
    "GITHUB_REPOSITORY": "me/activity",
    "SCAN_REPOS": "me/* team/app !me/old",
    "AUTHOR_EMAILS": "me@work.test Laptop@home.test",
    "COMMIT_NAME": "Me",
    "COMMIT_EMAIL": "me@public.test",
    "TIMEZONE": "Europe/Berlin",
    "FORGEJO_URL": "https://git.home.test/",
    "SCAN_TOKEN": "test-token",
}


class FakeApi:
    """Answers from a dictionary of paths without their query."""

    def __init__(self, answers: dict[str, Any]) -> None:
        self.answers = answers

    def get(self, path: str) -> Any:
        return self.answers[path.partition("?")[0]]

    def pages(self, path: str, key: str | None = None) -> Iterator[Any]:
        body = self.get(path)
        yield from body[key] if key else body


def repo(full_name: str, **changes: Any) -> dict[str, Any]:
    return {
        "full_name": full_name,
        "private": True,
        "mirror": False,
        "empty": False,
        "has_actions": False,
        **changes,
    }


def commit(
    sha: str, date: str, *, email: str = "me@work.test", message: str = "fix: x", parents: int = 1, **changes: Any
) -> dict[str, Any]:
    return {
        "sha": sha,
        "parents": [{}] * parents,
        "commit": {"message": message, "author": {"email": email, "date": date}},
        **changes,
    }


def git(root: Path, *args: str) -> str:
    return re.sub(
        r"\n$", "", subprocess.run(["git", "-C", root, *args], check=True, capture_output=True, text=True).stdout
    )
