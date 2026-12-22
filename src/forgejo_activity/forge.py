"""Find the repositories to scan and read their commits and CI runs."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from fnmatch import fnmatchcase
from pathlib import PurePosixPath
from typing import Any

from .api import Api
from .config import Config
from .errors import ActivityError
from .models import Activity, Commit, Repo, Run

WORKERS = 4
FINISHED = frozenset({"success", "failure", "cancelled"})
NANOSECONDS_PER_HOUR = 3.6e12


def list_repos(api: Api) -> list[Repo]:
    """Return every readable repository; mirrors and empty ones have no commits of their own."""
    return [
        Repo(
            full_name=item["full_name"],
            private=item["private"],
            has_actions=item.get("has_actions", False),
            has_own_commits=not (item["mirror"] or item["empty"]),
        )
        for item in api.pages("repos/search", "data")
    ]


def select_repos(repos: Iterable[Repo], patterns: Sequence[str], own: str) -> list[Repo]:
    """Return the repositories with commits that match the patterns, without this one."""
    repos = [repo for repo in repos if repo.has_own_commits]
    include = [pattern for pattern in patterns if not pattern.startswith("!")]
    exclude = [pattern[1:] for pattern in patterns if pattern.startswith("!")]
    for position, pattern in enumerate(include, 1):
        if not any(fnmatchcase(repo.full_name, pattern) for repo in repos):
            raise ActivityError(f"pattern {position} in SCAN_REPOS matches no readable repository")

    def matches(repo: Repo, candidates: Sequence[str]) -> bool:
        return any(fnmatchcase(repo.full_name, pattern) for pattern in candidates)

    return [r for r in repos if r.full_name != own and matches(r, include) and not matches(r, exclude)]


def parse_commit(item: dict[str, Any], config: Config, today: dt.date) -> Commit | None:
    """Return the commit if it counts: my own, not a merge, on a finished day."""
    author = item["commit"]["author"]
    if author["email"].lower() not in config.author_emails or len(item["parents"] or []) > 1:
        return None
    day = dt.datetime.fromisoformat(author["date"]).astimezone(config.timezone).date()
    if day >= today:
        return None
    changes = item.get("stats") or {}
    return Commit(
        day=day,
        subject=item["commit"]["message"].partition("\n")[0],
        added=changes.get("additions", 0),
        deleted=changes.get("deletions", 0),
        suffixes=frozenset(PurePosixPath(f["filename"]).suffix.lower() for f in item.get("files") or []),
    )


def _read_commits(api: Api, repo: Repo, config: Config, today: dt.date) -> dict[str, Commit]:
    path = f"repos/{repo.full_name}/commits?stat=true&files=true&verification=false"
    parsed = ((item["sha"], parse_commit(item, config, today)) for item in api.pages(path))
    return {sha: commit for sha, commit in parsed if commit}


def _read_runs(api: Api, repo: Repo) -> tuple[list[Run], int]:
    if not repo.has_actions:
        return [], 0
    base = f"repos/{repo.full_name}/actions"
    runs = [
        Run(item["status"], item["created"], (item.get("duration") or 0) / NANOSECONDS_PER_HOUR)
        for item in api.pages(f"{base}/runs", "workflow_runs")
        if item["status"] in FINISHED
    ]
    return runs, api.get(f"{base}/tasks?limit=1")["total_count"]


def read_activity(api: Api, repos: Sequence[Repo], config: Config, today: dt.date) -> Activity:
    """Read all repositories; a commit found in several of them counts once."""
    with ThreadPoolExecutor(WORKERS) as pool:
        commits = pool.map(lambda repo: _read_commits(api, repo, config, today), repos)
        runs = pool.map(lambda repo: _read_runs(api, repo), repos)
        by_sha = {sha: commit for found in commits for sha, commit in found.items()}
        ci = list(runs)
    return Activity(
        commits=tuple(by_sha.values()),
        runs=tuple(run for found, _ in ci for run in found),
        jobs=sum(jobs for _, jobs in ci),
    )
