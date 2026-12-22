"""The Git history of this repository: placeholder commits and generated files."""

from __future__ import annotations

import datetime as dt
import re
import subprocess
from collections import Counter
from collections.abc import Iterator, Mapping
from pathlib import Path

from .errors import ActivityError

BOT_NAME = "activity bot"
BOT_EMAIL = "bot@noreply.invalid"
SUBJECT = re.compile(r"activity: (\d{4}-\d{2}-\d{2})")


class History:
    """A checked-out Git repository."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def _git(self, *args: str, stdin: bytes | None = None) -> bytes:
        try:
            return subprocess.run(["git", "-C", self.root, *args], check=True, capture_output=True, input=stdin).stdout
        except subprocess.CalledProcessError as error:
            detail = error.stderr.decode(errors="replace").strip()
            raise ActivityError(f"git {args[0]} failed: {detail}") from None

    def activity_days(self) -> dict[str, int]:
        """Count the placeholder commits per day."""
        subjects = self._git("log", "--format=%s").decode().splitlines()
        return dict(Counter(match[1] for subject in subjects if (match := SUBJECT.fullmatch(subject))))

    def add_activity(self, days: Mapping[str, int], name: str, email: str, timezone: dt.tzinfo) -> None:
        """Append empty commits to the current branch, all dated noon."""
        branch = self._git("symbolic-ref", "HEAD").decode().strip()
        parent = f"from {self._git('rev-parse', 'HEAD').decode().strip()}\n"
        stream = []
        for day, count in days.items():
            noon = dt.datetime.combine(dt.date.fromisoformat(day), dt.time(12), timezone)
            person = f"{name} <{email}> {int(noon.timestamp())} {noon:%z}"
            message = f"activity: {day}\n"
            header = f"commit {branch}\nauthor {person}\ncommitter {person}\ndata {len(message)}\n{message}"
            for _ in range(count):
                stream.append(f"{header}{parent}\n")
                parent = ""  # Later commits follow the one before them.
        self._git("fast-import", "--quiet", stdin="".join(stream).encode())

    def commit_files(self, files: Mapping[str, str]) -> None:
        """Write the generated files and commit them as the bot if they changed."""
        write_files(self.root, files)
        self._git("add", "--", *files)
        if self._git("status", "--porcelain", "--", *files):
            identity = ("-c", f"user.name={BOT_NAME}", "-c", f"user.email={BOT_EMAIL}")
            self._git(*identity, "commit", "--quiet", "--message", "chore: update statistics")

    def push(self) -> None:
        """Push the current branch."""
        self._git("push", "origin", "HEAD")

    def objects(self) -> Iterator[tuple[str, str, str]]:
        """Yield (type, path, text) for every commit and every file version."""
        listing = self._git("rev-list", "--objects", "--all").decode().splitlines()
        paths = {sha: path for sha, _, path in (line.partition(" ") for line in listing)}
        output = self._git("cat-file", "--batch", stdin="".join(f"{sha}\n" for sha in paths).encode())
        position = 0
        while position < len(output):
            header_end = output.index(b"\n", position)
            sha, kind, size = output[position:header_end].decode().split()
            body_end = header_end + 1 + int(size)
            # Trees are binary; the names in them are the paths already listed.
            text = "" if kind == "tree" else output[header_end + 1 : body_end].decode(errors="replace")
            yield kind, paths[sha], text
            position = body_end + 1


def write_files(root: Path, files: Mapping[str, str]) -> None:
    """Write texts to paths below a folder."""
    for path, text in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
