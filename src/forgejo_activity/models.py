"""The data passed between the modules."""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class Repo:
    """A repository on the Forgejo server."""

    full_name: str
    private: bool
    has_actions: bool = False
    has_own_commits: bool = True

    @property
    def owner(self) -> str:
        """The user or organization the repository belongs to."""
        return self.full_name.split("/")[0]

    @property
    def name(self) -> str:
        """The repository name without its owner."""
        return self.full_name.split("/")[1]


@dataclass(frozen=True)
class Commit:
    """The few facts about a commit that the statistics need."""

    day: dt.date
    subject: str
    added: int = 0
    deleted: int = 0
    suffixes: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Run:
    """A finished CI run."""

    status: str
    created: str
    hours: float


@dataclass(frozen=True)
class Activity:
    """Everything read from the Forgejo server."""

    commits: tuple[Commit, ...]
    runs: tuple[Run, ...]
    jobs: int


@dataclass(frozen=True)
class CommitStats:
    """Totals over all counted commits."""

    days: dict[str, int]
    languages: dict[str, int]
    features: int
    fixes: int
    docs: int
    shrinking: int
    reverts: int
    streak: int

    @property
    def total(self) -> int:
        """Number of commits."""
        return sum(self.days.values())


@dataclass
class CiMonth:
    """CI runs of one month and the hours they took, by result."""

    runs: int = 0
    success: float = 0.0
    failure: float = 0.0
    cancelled: float = 0.0


@dataclass(frozen=True)
class CiStats:
    """Totals over all CI runs."""

    months: dict[str, CiMonth] = field(default_factory=dict)
    jobs: int = 0
    green: int = 0
    red: int = 0

    @property
    def runs(self) -> int:
        """Number of finished runs."""
        return sum(month.runs for month in self.months.values())

    @property
    def failed_hours(self) -> float:
        """Hours spent on runs that failed."""
        return sum(month.failure for month in self.months.values())

    @property
    def cancelled_hours(self) -> float:
        """Hours spent on runs that were cancelled."""
        return sum(month.cancelled for month in self.months.values())

    @property
    def wasted_hours(self) -> float:
        """Hours spent on runs without a useful result."""
        return self.failed_hours + self.cancelled_hours

    @property
    def hours(self) -> float:
        """Hours spent on all runs."""
        return self.wasted_hours + sum(month.success for month in self.months.values())

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> CiStats:
        """Read what `Stats.to_json` wrote."""
        months = {name: CiMonth(**month) for name, month in data["months"].items()}
        return cls(months, data["jobs"], data["green"], data["red"])


@dataclass(frozen=True)
class Stats:
    """The published numbers."""

    commits: CommitStats
    ci: CiStats

    def to_json(self) -> dict[str, Any]:
        """Return plain data for stats.json."""
        return asdict(self)
