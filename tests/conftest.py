from pathlib import Path

import pytest

from .fakes import git


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """A repository with one real commit and an empty statistics section."""
    path = tmp_path / "repository"
    path.mkdir()
    git(path, "init", "--quiet", "--initial-branch", "main")
    git(path, "config", "user.name", "Test")
    git(path, "config", "user.email", "test@public.test")
    (path / "README.md").write_text("# Hello\n\n<!-- stats:start -->\n<!-- stats:end -->\n", encoding="utf-8")
    git(path, "add", ".")
    git(path, "commit", "--quiet", "--message", "feat: start")
    return path
