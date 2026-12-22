"""Write the statistics into the README."""

from __future__ import annotations

import datetime as dt
import json

from .errors import ActivityError
from .models import CiStats, CommitStats, Stats

START = "<!-- stats:start -->"
END = "<!-- stats:end -->"
TOP_LANGUAGES = 3


def _count(number: int, noun: str) -> str:
    return f"{number:,} {noun}" if number == 1 else f"{number:,} {noun}s"


def _join(words: list[str]) -> str:
    return " and ".join([", ".join(words[:-1]), words[-1]] if len(words) > 1 else words)


def _summary(commits: CommitStats) -> str:
    text = f"So far: **{_count(commits.total, 'commit')} on {_count(len(commits.days), 'day')}**"
    if commits.streak > 1:
        text += f", {commits.streak} of them in a row"
    if commits.languages:
        text += f". Mostly {_join(list(commits.languages)[:TOP_LANGUAGES])}"
    return f"{text}."


def _ci_lines(ci: CiStats) -> list[str]:
    if not ci.hours:
        return []
    share = ci.wasted_hours / ci.hours
    return [
        f"🔥 {ci.wasted_hours:.0f} of {ci.hours:.0f} CI hours ended in nothing. That's {share:.0%}.",
        f"🟢 Longest row of green CI runs: {ci.green}. Longest row of red ones: {ci.red}.",
    ]


def _commit_lines(commits: CommitStats) -> list[str]:
    lines = [
        f"📚 {_count(commits.docs, 'commit')} just for documentation. Nobody asked for it.",
        f"🧹 {_count(commits.shrinking, 'commit')} deleted more than they added. The best kind.",
        f"↩️ {_count(commits.reverts, 'revert')}. Careful or stubborn, you decide.",
    ]
    if commits.fixes:
        lines.insert(0, f"🐛 {commits.features / commits.fixes:.1f} new features for every bug fix.")
    return lines


def section(stats: Stats, today: dt.date) -> str:
    """Return the statistics as Markdown."""
    lines = [*_ci_lines(stats.ci), *_commit_lines(stats.commits)]
    return "\n".join(
        [
            _summary(stats.commits),
            "",
            *(f"- {line}" for line in lines),
            "",
            f"_Last synced: {today.day} {today:%B %Y}_",
        ]
    )


def render(readme: str, stats: Stats, today: dt.date) -> dict[str, str]:
    """Return every generated file as path and text."""
    before, start, rest = readme.partition(START)
    _, end, after = rest.partition(END)
    if not (start and end):
        raise ActivityError("README.md has no statistics markers")
    return {
        "README.md": f"{before}{START}\n{section(stats, today)}\n{END}{after}",
        "stats.json": json.dumps(stats.to_json(), indent=2) + "\n",
    }
