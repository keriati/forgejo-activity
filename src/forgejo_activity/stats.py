"""Turn commits and CI runs into the published numbers."""

from __future__ import annotations

import datetime as dt
import re
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import replace
from itertools import pairwise

from .models import CiMonth, CiStats, Commit, CommitStats, Run

# Longer runs were mostly waiting for a runner that was switched off.
MAX_RUN_HOURS = 3
CONVENTIONAL = re.compile(r"(\w+)(?:\([^)]*\))?!?:")

_SUFFIXES = {
    "Assembly": ".asm .s",
    "Astro": ".astro",
    "C": ".c .h",
    "C++": ".cc .cpp .hpp",
    "CSS": ".css .scss",
    "Go": ".go",
    "HTML": ".html",
    "Java": ".java",
    "JavaScript": ".js .mjs .cjs .jsx",
    "Kotlin": ".kt",
    "Lua": ".lua",
    "PHP": ".php",
    "PowerShell": ".ps1",
    "Python": ".py",
    "Ruby": ".rb",
    "Rust": ".rs",
    "Shell": ".sh .bash .zsh",
    "SQL": ".sql",
    "Swift": ".swift",
    "TypeScript": ".ts .tsx",
    "Vue": ".vue",
    "WGSL": ".wgsl",
}
LANGUAGES = {suffix: language for language, suffixes in _SUFFIXES.items() for suffix in suffixes.split()}


def longest_streak(flags: Iterable[bool]) -> int:
    """Return the length of the longest unbroken row of true values."""
    best = current = 0
    for flag in flags:
        current = current + 1 if flag else 0
        best = max(best, current)
    return best


def day_streak(days: Iterable[dt.date]) -> int:
    """Return the most days in a row."""
    ordered = sorted(set(days))
    if not ordered:
        return 0
    return 1 + longest_streak((after - before).days == 1 for before, after in pairwise(ordered))


def commit_stats(commits: Iterable[Commit]) -> CommitStats:
    """Summarize the commits."""
    commits = list(commits)
    days = Counter(commit.day for commit in commits)
    languages: Counter[str] = Counter()
    kinds: Counter[str] = Counter()
    for commit in commits:
        languages.update({LANGUAGES[suffix] for suffix in commit.suffixes if suffix in LANGUAGES})
        if match := CONVENTIONAL.match(commit.subject):
            kinds[match[1].lower()] += 1
    return CommitStats(
        days={day.isoformat(): count for day, count in sorted(days.items())},
        languages=dict(sorted(languages.items(), key=lambda item: (-item[1], item[0]))),
        features=kinds["feat"],
        fixes=kinds["fix"],
        docs=kinds["docs"],
        shrinking=sum(commit.deleted > commit.added for commit in commits),
        reverts=sum(commit.subject.lower().startswith("revert") for commit in commits),
        streak=day_streak(days),
    )


def _by_month(runs: Iterable[Run]) -> dict[str, CiMonth]:
    months: dict[str, CiMonth] = {}
    for run in runs:
        month = months.setdefault(run.created[:7], CiMonth())
        month.runs += 1
        if run.hours <= MAX_RUN_HOURS:
            setattr(month, run.status, getattr(month, run.status) + run.hours)
    return {
        name: replace(
            month,
            success=round(month.success, 2),
            failure=round(month.failure, 2),
            cancelled=round(month.cancelled, 2),
        )
        for name, month in months.items()
    }


def ci_stats(runs: Iterable[Run], jobs: int, saved: CiStats) -> CiStats:
    """Summarize the CI runs, keeping saved numbers whose runs were deleted since."""
    runs = sorted(runs, key=lambda run: run.created)
    months = _by_month(runs)
    for name, month in saved.months.items():
        if name not in months or month.runs > months[name].runs:
            months[name] = month
    # A cancelled run says nothing about the code, so it does not end a streak.
    results = [run.status for run in runs if run.status != "cancelled"]
    return CiStats(
        months=dict(sorted(months.items())),
        jobs=max(jobs, saved.jobs),
        green=max(longest_streak(result == "success" for result in results), saved.green),
        red=max(longest_streak(result == "failure" for result in results), saved.red),
    )


def missing_days(counted: Mapping[str, int], existing: Mapping[str, int]) -> dict[str, int]:
    """Return how many activity commits each day still needs."""
    gaps = {day: count - existing.get(day, 0) for day, count in sorted(counted.items())}
    return {day: gap for day, gap in gaps.items() if gap > 0}
