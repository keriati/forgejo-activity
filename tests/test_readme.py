import datetime as dt
import json
from dataclasses import replace

import pytest

from forgejo_activity import readme
from forgejo_activity.errors import ActivityError
from forgejo_activity.models import CiMonth, CiStats, CommitStats, Stats

TODAY = dt.date(2026, 1, 8)
LANGUAGES = {"Rust": 9, "C++": 3, "Go": 2, "Lua": 1}
COMMITS = CommitStats({"2026-01-06": 1, "2026-01-07": 1200}, LANGUAGES, 6, 4, 5, 2, 1, 2)
CI = CiStats({"2026-01": CiMonth(1500, 6.0, 1.0, 1.0)}, 2000, 8, 2)
TEMPLATE = "before\n<!-- stats:start -->\nold\n<!-- stats:end -->\nafter\n"


def test_writes_the_statistics_as_text() -> None:
    assert readme.section(Stats(COMMITS, CI), TODAY).splitlines() == [
        "So far: **1,201 commits on 2 days**, 2 of them in a row. Mostly Rust, C++ and Go.",
        "",
        "- 🔥 2 of 8 CI hours ended in nothing. That's 25%.",
        "- 🟢 Longest row of green CI runs: 8. Longest row of red ones: 2.",
        "- 🐛 1.5 new features for every bug fix.",
        "- 📚 5 commits just for documentation. Nobody asked for it.",
        "- 🧹 2 commits deleted more than they added. The best kind.",
        "- ↩️ 1 revert. Careful or stubborn, you decide.",
        "",
        "_Last synced: 8 January 2026_",
    ]


def test_leaves_out_what_has_no_data() -> None:
    commits = replace(COMMITS, days={"2026-01-07": 1}, languages={}, fixes=0, streak=1)
    text = readme.section(Stats(commits, CiStats()), TODAY)
    assert text.startswith("So far: **1 commit on 1 day**.\n")
    assert "CI" not in text
    assert "bug fix" not in text


@pytest.mark.parametrize(("count", "expected"), [(1, "Mostly Rust."), (2, "Mostly Rust and C++.")])
def test_names_fewer_languages(count: int, expected: str) -> None:
    commits = replace(COMMITS, languages=dict(list(LANGUAGES.items())[:count]))
    assert expected in readme.section(Stats(commits, CI), TODAY)


def test_replaces_only_the_statistics() -> None:
    files = readme.render(TEMPLATE, Stats(COMMITS, CI), TODAY)
    text = files["README.md"]
    assert text.startswith("before\n<!-- stats:start -->\nSo far")
    assert text.endswith("2026_\n<!-- stats:end -->\nafter\n")
    assert "old" not in text
    assert readme.render(text, Stats(COMMITS, CI), TODAY)["README.md"] == text
    assert CiStats.from_json(json.loads(files["stats.json"])["ci"]) == CI


def test_needs_markers() -> None:
    with pytest.raises(ActivityError, match="markers"):
        readme.render("nothing here", Stats(COMMITS, CI), TODAY)
