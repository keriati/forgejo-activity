import json
from pathlib import Path
from typing import Any

import pytest

from forgejo_activity import cli
from forgejo_activity.config import Config

from .fakes import ENV, FakeApi, commit, git, repo


def answers() -> dict[str, Any]:
    return {
        "repos/search": {"data": [repo("me/secret"), repo("team/app"), repo("me/hidden", empty=True)]},
        "repos/me/secret/commits": [
            commit("a", "2026-01-01T10:00:00Z"),
            commit("b", "2026-01-01T11:00:00Z"),
        ],
        "repos/team/app/commits": [commit("c", "2026-01-02T10:00:00Z")],
    }


@pytest.fixture
def forge(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Settings and a server with three commits; tests may change the answers."""
    content = answers()
    for name, value in {**ENV, "SCAN_REPOS": "me/* team/app"}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("API_COMMAND", raising=False)
    monkeypatch.setattr(cli, "_connect", lambda _: FakeApi(content))
    return content


def activity(root: Path, branch: str = "HEAD") -> int:
    return git(root, "log", "--format=%s", branch).count("activity: ")


@pytest.mark.usefixtures("forge")
def test_syncs_and_pushes_once(root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    remote = tmp_path / "remote.git"
    git(root, "init", "--quiet", "--bare", str(remote))
    git(root, "remote", "add", "origin", str(remote))
    for _ in range(2):
        assert cli.main(["--root", str(root), "--push"]) == 0
    assert activity(remote, "main") == 3
    assert json.loads((root / "stats.json").read_text())["commits"]["days"] == {"2026-01-01": 2, "2026-01-02": 1}
    output = capsys.readouterr().out
    assert "secret" not in output
    assert output.endswith("pushed\n")


@pytest.mark.usefixtures("forge")
def test_preview_changes_nothing(root: Path, tmp_path: Path) -> None:
    assert cli.main(["--root", str(root), "--preview", str(tmp_path / "preview")]) == 0
    assert "**3 commits on 2 days**, 2 of them in a row" in (tmp_path / "preview/README.md").read_text()
    assert activity(root) == 0
    assert git(root, "status", "--porcelain") == ""


def test_keeps_surplus_commits(root: Path, forge: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["--root", str(root)]) == 0
    forge["repos/me/secret/commits"].pop()
    assert cli.main(["--root", str(root)]) == 0
    assert activity(root) == 3
    assert "1 days have more" in capsys.readouterr().out


@pytest.mark.usefixtures("forge")
@pytest.mark.parametrize("name", ["secret", "hidden"])
def test_a_leak_stops_the_push(root: Path, name: str, capsys: pytest.CaptureFixture[str]) -> None:
    git(root, "commit", "--quiet", "--allow-empty", "--message", f"docs: mention {name}")
    assert cli.main(["--root", str(root), "--push"]) == 1
    assert "nothing was pushed" in capsys.readouterr().err


def test_stops_without_commits(root: Path, forge: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    forge["repos/me/secret/commits"] = forge["repos/team/app/commits"] = []
    assert cli.main(["--root", str(root)]) == 1
    assert "AUTHOR_EMAILS" in capsys.readouterr().err


@pytest.mark.parametrize("extra", [{}, {"API_COMMAND": "client api"}])
def test_connects_by_token_or_command(extra: dict[str, str]) -> None:
    assert cli._connect(Config.from_env({**ENV, **extra}))
