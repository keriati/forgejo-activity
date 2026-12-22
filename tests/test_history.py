import zoneinfo
from pathlib import Path

import pytest

from forgejo_activity.errors import ActivityError
from forgejo_activity.history import History

from .fakes import git

BERLIN = zoneinfo.ZoneInfo("Europe/Berlin")


def test_adds_empty_commits_at_noon(root: Path) -> None:
    history = History(root)
    history.add_activity({"2026-01-02": 2, "2026-07-01": 1}, "Me", "me@public.test", BERLIN)
    assert git(root, "log", "-3", "--format=%an %ae %aI").splitlines() == [
        "Me me@public.test 2026-07-01T12:00:00+02:00",
        "Me me@public.test 2026-01-02T12:00:00+01:00",
        "Me me@public.test 2026-01-02T12:00:00+01:00",
    ]
    assert git(root, "diff", "HEAD~3", "HEAD") == ""
    assert git(root, "status", "--porcelain") == ""
    assert history.activity_days() == {"2026-01-02": 2, "2026-07-01": 1}


def test_commits_files_only_when_they_change(root: Path) -> None:
    history = History(root)
    for _ in range(2):
        history.commit_files({"folder/new.txt": "text\n"})
    assert git(root, "log", "--format=%ae").splitlines() == ["bot@noreply.invalid", "test@public.test"]


def test_lists_old_versions_and_messages(root: Path) -> None:
    (root / "note.txt").write_text("old words", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "--quiet", "--message", "add a note")
    git(root, "rm", "--quiet", "note.txt")
    git(root, "commit", "--quiet", "--message", "remove it")
    objects = list(History(root).objects())
    assert ("blob", "note.txt", "old words") in objects
    assert any(kind == "commit" and "add a note" in text for kind, _, text in objects)


def test_reports_what_git_said(root: Path) -> None:
    with pytest.raises(ActivityError, match=r"git push failed: .*origin"):
        History(root).push()
