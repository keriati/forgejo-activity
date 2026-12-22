"""Command line: read, count, render, commit, check, push."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from . import forge, privacy, readme, stats
from .api import Api, ForgejoApi, command_fetch, http_fetch
from .config import Config
from .errors import ActivityError
from .history import History, write_files
from .models import CiStats, Stats


def _arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="forgejo_activity", description="Sync the activity of a private Forgejo.")
    parser.add_argument("--root", type=Path, default=Path(), help="the checked-out repository")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preview", type=Path, metavar="DIR", help="only write the generated files to DIR")
    mode.add_argument("--push", action="store_true", help="push after the privacy check")
    return parser.parse_args(argv)


def _connect(config: Config) -> Api:
    if config.api_command:
        return ForgejoApi(command_fetch(config.api_command))
    return ForgejoApi(http_fetch(config.forgejo_url, config.token))


def _saved_ci(root: Path) -> CiStats:
    path = root / "stats.json"
    return CiStats.from_json(json.loads(path.read_text(encoding="utf-8"))["ci"]) if path.exists() else CiStats()


def _report(counted: Mapping[str, int], existing: Mapping[str, int], missing: Mapping[str, int]) -> None:
    columns = (counted, existing, missing)
    print(f"{'day':<12}{'counted':>8}{'there':>8}{'to add':>8}")
    for day in sorted({*counted, *existing}):
        print(f"{day:<12}" + "".join(f"{column.get(day, 0):>8}" for column in columns))
    print(f"{'total':<12}" + "".join(f"{sum(column.values()):>8}" for column in columns))
    if surplus := sum(count > counted.get(day, 0) for day, count in existing.items()):
        print(f"{surplus} days have more activity commits than counted; they stay as they are")


def sync(options: argparse.Namespace, config: Config, api: Api, today: dt.date) -> None:
    """Bring the repository up to date with everything before today."""
    history = History(options.root)
    repos = forge.list_repos(api)
    scanned = forge.select_repos(repos, config.scan_repos, config.repository)
    activity = forge.read_activity(api, scanned, config, today)
    if not activity.commits:
        raise ActivityError("no own commits found; check AUTHOR_EMAILS")

    numbers = Stats(
        commits=stats.commit_stats(activity.commits),
        ci=stats.ci_stats(activity.runs, activity.jobs, _saved_ci(options.root)),
    )
    existing = history.activity_days()
    missing = stats.missing_days(numbers.commits.days, existing)
    print(f"{len(scanned)} repositories, {numbers.commits.total} commits, {numbers.ci.runs} CI runs")
    _report(numbers.commits.days, existing, missing)

    text = (options.root / "README.md").read_text(encoding="utf-8")
    files = readme.render(text, numbers, today)
    if options.preview:
        write_files(options.preview, files)
    else:
        history.add_activity(missing, config.commit_name, config.commit_email, config.timezone)
        history.commit_files(files)

    terms = privacy.private_terms(repos, scanned, config)
    generated = (("generated", path, content) for path, content in files.items())
    if leaks := privacy.find_leaks([*history.objects(), *generated], terms):
        raise ActivityError("private names found, nothing was pushed:\n  " + "\n  ".join(leaks))
    print(f"privacy check passed for {len(terms)} names")
    if options.push:
        history.push()
        print("pushed")


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command and return its exit status."""
    options = _arguments(argv)
    try:
        config = Config.from_env(os.environ)
        sync(options, config, _connect(config), dt.datetime.now(config.timezone).date())
    except ActivityError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0
