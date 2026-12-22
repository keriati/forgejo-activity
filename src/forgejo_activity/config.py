"""Settings, read from environment variables."""

from __future__ import annotations

import datetime as dt
import shlex
import zoneinfo
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import urlsplit

from .errors import ActivityError


@dataclass(frozen=True)
class Config:
    """Everything a sync needs to know."""

    repository: str
    scan_repos: tuple[str, ...]
    author_emails: frozenset[str]
    commit_name: str
    commit_email: str
    timezone: dt.tzinfo
    forgejo_url: str
    token: str
    api_command: tuple[str, ...]
    leak_allow: frozenset[str]

    @property
    def host(self) -> str:
        """Host name of the Forgejo server, or an empty string."""
        return urlsplit(self.forgejo_url).hostname or ""

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> Config:
        """Read the settings and fail on the first missing one."""

        def optional(name: str) -> str:
            return env.get(name, "").strip()

        def required(name: str) -> str:
            value = optional(name)
            if not value:
                raise ActivityError(f"{name} is not set")
            return value

        try:
            timezone = zoneinfo.ZoneInfo(required("TIMEZONE"))
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            raise ActivityError("TIMEZONE is not a known time zone") from None

        config = cls(
            repository=required("GITHUB_REPOSITORY"),
            scan_repos=tuple(required("SCAN_REPOS").split()),
            author_emails=frozenset(required("AUTHOR_EMAILS").lower().split()),
            commit_name=required("COMMIT_NAME"),
            commit_email=required("COMMIT_EMAIL"),
            timezone=timezone,
            forgejo_url=optional("FORGEJO_URL").rstrip("/"),
            token=optional("SCAN_TOKEN"),
            api_command=tuple(shlex.split(optional("API_COMMAND"))),
            leak_allow=frozenset(optional("LEAK_ALLOW").lower().split()),
        )
        if not config.api_command and not (config.forgejo_url and config.token):
            raise ActivityError("set FORGEJO_URL and SCAN_TOKEN, or API_COMMAND")
        return config
