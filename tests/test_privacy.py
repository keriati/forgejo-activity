from forgejo_activity import privacy
from forgejo_activity.config import Config
from forgejo_activity.models import Repo

from .fakes import ENV


def test_collects_private_and_scanned_names() -> None:
    scanned = [Repo("team/App", False)]
    repos = [
        *scanned,
        Repo("me/secret", True),
        Repo("me/activity", True),
        Repo("open/tool", False),
    ]
    config = Config.from_env({**ENV, "LEAK_ALLOW": "app"})
    assert privacy.private_terms(repos, scanned, config) == {
        "team/app",
        "team",
        "me/secret",
        "secret",
        "me@work.test",
        "laptop@home.test",
        "git.home.test",
    }


def test_finds_whole_words_without_repeating_them() -> None:
    objects = [
        ("blob", "notes.md", "about Secret-App."),
        ("blob", "secret-app/x", ""),
        ("blob", "fine.md", "my-secret-app and secret-apps"),
        ("commit", "", "author <me@work.test>"),
    ]
    assert privacy.find_leaks(objects, {"secret-app", "me@work.test"}) == [
        "blob notes.md",
        "blob (name hidden)",
        "commit",
    ]


def test_nothing_to_look_for() -> None:
    assert privacy.find_leaks([("blob", "a", "b")], set()) == []
