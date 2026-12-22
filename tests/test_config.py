import pytest

from forgejo_activity.config import Config
from forgejo_activity.errors import ActivityError

from .fakes import ENV


def test_reads_settings() -> None:
    config = Config.from_env(ENV)
    assert config.scan_repos == ("me/*", "team/app", "!me/old")
    assert config.author_emails == {"me@work.test", "laptop@home.test"}
    assert config.forgejo_url == "https://git.home.test"
    assert config.host == "git.home.test"


@pytest.mark.parametrize("name", ["SCAN_REPOS", "AUTHOR_EMAILS", "COMMIT_EMAIL", "TIMEZONE"])
def test_names_a_missing_setting(name: str) -> None:
    with pytest.raises(ActivityError, match=f"{name} is not set"):
        Config.from_env({**ENV, name: " "})


def test_rejects_an_unknown_time_zone() -> None:
    with pytest.raises(ActivityError, match="TIMEZONE"):
        Config.from_env({**ENV, "TIMEZONE": "Moon/Base"})


def test_needs_a_token_or_a_command() -> None:
    without_token = {**ENV, "SCAN_TOKEN": ""}
    with pytest.raises(ActivityError, match="API_COMMAND"):
        Config.from_env(without_token)
    assert Config.from_env({**without_token, "API_COMMAND": "client api"}).api_command == ("client", "api")
