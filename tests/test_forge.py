import datetime as dt

import pytest

from forgejo_activity import forge
from forgejo_activity.config import Config
from forgejo_activity.errors import ActivityError
from forgejo_activity.models import Repo

from .fakes import ENV, FakeApi, commit, repo

CONFIG = Config.from_env(ENV)
TODAY = dt.date(2026, 1, 3)


def test_lists_all_repositories_and_marks_those_without_commits() -> None:
    found = [repo("me/one", has_actions=True), repo("me/copy", mirror=True), repo("me/new", empty=True)]
    assert forge.list_repos(FakeApi({"repos/search": {"data": found}})) == [
        Repo("me/one", True, has_actions=True),
        Repo("me/copy", True, has_own_commits=False),
        Repo("me/new", True, has_own_commits=False),
    ]


def test_selects_by_pattern_without_itself() -> None:
    repos = [Repo(name, True) for name in ("me/one", "me/old", "me/activity", "team/app", "team/web")]
    repos.append(Repo("me/copy", True, has_own_commits=False))
    selected = forge.select_repos(repos, CONFIG.scan_repos, CONFIG.repository)
    assert [found.full_name for found in selected] == ["me/one", "team/app"]


def test_an_unmatched_pattern_stops_without_naming_it() -> None:
    with pytest.raises(ActivityError, match="pattern 2") as caught:
        forge.select_repos([Repo("me/one", True)], ["me/*", "me/gone"], "me/activity")
    assert "gone" not in str(caught.value)


@pytest.mark.parametrize(
    ("item", "day"),
    [
        (commit("a", "2026-01-01T23:30:00Z"), dt.date(2026, 1, 2)),  # Already the next day in Berlin.
        (commit("b", "2026-01-01T10:00:00Z", email="LAPTOP@home.test"), dt.date(2026, 1, 1)),
        (commit("c", "2026-01-01T10:00:00Z", email="other@work.test"), None),
        (commit("d", "2026-01-01T10:00:00Z", parents=2), None),
        (commit("e", "2026-01-02T23:30:00Z"), None),  # Today is not finished.
    ],
)
def test_counts_only_own_finished_days(item: dict[str, object], day: dt.date | None) -> None:
    parsed = forge.parse_commit(item, CONFIG, TODAY)
    assert (parsed.day if parsed else None) == day


def test_reads_commits_once_and_finished_runs() -> None:
    shared = commit(
        "a",
        "2026-01-01T10:00:00Z",
        message="feat: x\n\nbody",
        stats={"additions": 3, "deletions": 1},
        files=[{"filename": "src/Main.RS"}, {"filename": "Makefile"}],
    )
    api = FakeApi(
        {
            "repos/me/one/commits": [shared],
            "repos/me/two/commits": [shared, commit("b", "2026-01-02T10:00:00Z")],
            "repos/me/one/actions/runs": {
                "workflow_runs": [
                    {"status": "success", "created": "2026-01-01T10:00:00Z", "duration": 1_800_000_000_000},
                    {"status": "running", "created": "2026-01-01T11:00:00Z"},
                    {"status": "cancelled", "created": "2026-01-01T12:00:00Z"},
                ]
            },
            "repos/me/one/actions/tasks": {"total_count": 7},
        }
    )
    activity = forge.read_activity(api, [Repo("me/one", True, True), Repo("me/two", True)], CONFIG, TODAY)
    assert len(activity.commits) == 2
    first = activity.commits[0]
    assert (first.subject, first.added, first.deleted, first.suffixes) == ("feat: x", 3, 1, frozenset({".rs", ""}))
    assert [run.hours for run in activity.runs] == [0.5, 0]
    assert activity.jobs == 7
