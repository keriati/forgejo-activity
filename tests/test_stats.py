import datetime as dt

from forgejo_activity import stats
from forgejo_activity.models import CiMonth, CiStats, Commit, Run

DAY = dt.date(2026, 1, 1)


def test_streaks() -> None:
    assert stats.longest_streak([True, True, False, True]) == 2
    assert stats.day_streak([]) == 0
    assert stats.day_streak([DAY, DAY + dt.timedelta(1), DAY + dt.timedelta(3)]) == 2


def test_summarizes_commits() -> None:
    result = stats.commit_stats(
        [
            Commit(DAY, "feat(ui)!: a", 5, 1, frozenset({".ts", ".tsx", ".lock"})),
            Commit(DAY, "fix: b", 1, 9, frozenset({".ts", ".py"})),
            Commit(DAY, "docs: c"),
            Commit(DAY + dt.timedelta(1), 'Revert "feat: a"'),
        ]
    )
    assert result.days == {"2026-01-01": 3, "2026-01-02": 1}
    assert result.languages == {"TypeScript": 2, "Python": 1}
    assert (result.features, result.fixes, result.docs) == (1, 1, 1)
    assert (result.shrinking, result.reverts, result.streak, result.total) == (1, 1, 2, 4)


def test_long_runs_were_waiting_and_add_no_hours() -> None:
    runs = [
        Run("failure", "2026-01-01T00:00:00Z", 1.0),
        Run("cancelled", "2026-01-02T00:00:00Z", 24.0),
        Run("failure", "2026-01-03T00:00:00Z", 0.5),
        Run("success", "2026-02-01T00:00:00Z", 0.5),
    ]
    result = stats.ci_stats(runs, 9, CiStats())
    assert result.months == {"2026-01": CiMonth(3, failure=1.5), "2026-02": CiMonth(1, success=0.5)}
    assert (result.runs, result.hours, result.wasted_hours) == (4, 2.0, 1.5)
    assert (result.green, result.red, result.jobs) == (1, 2, 9)


def test_saved_numbers_survive_deleted_runs() -> None:
    saved = CiStats({"2025-12": CiMonth(4), "2026-01": CiMonth(9), "2026-02": CiMonth(1)}, 40, 7, 3)
    runs = [Run("success", "2026-01-01T00:00:00Z", 1), *[Run("success", "2026-02-01T00:00:00Z", 1)] * 2]
    result = stats.ci_stats(runs, 5, saved)
    assert {name: month.runs for name, month in result.months.items()} == {"2025-12": 4, "2026-01": 9, "2026-02": 2}
    assert (result.jobs, result.green, result.red) == (40, 7, 3)


def test_missing_days_are_never_negative() -> None:
    assert stats.missing_days({"a": 3, "b": 1, "c": 2}, {"a": 1, "b": 5}) == {"a": 2, "c": 2}
