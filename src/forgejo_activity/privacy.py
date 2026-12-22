"""Make sure nothing private ends up in this public repository."""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable

from .config import Config
from .models import Repo


def private_terms(repos: Iterable[Repo], scanned: Collection[Repo], config: Config) -> set[str]:
    """Return the names that must not appear: repositories, owners, addresses, the server."""
    own_owner, own_name = config.repository.lower().split("/")
    terms = {*config.author_emails, config.host}
    for repo in repos:
        if repo.private or repo in scanned:
            terms |= {repo.full_name.lower(), repo.owner.lower(), repo.name.lower()}
    return terms - {"", own_owner, own_name, f"{own_owner}/{own_name}"} - config.leak_allow


def find_leaks(objects: Iterable[tuple[str, str, str]], terms: Collection[str]) -> list[str]:
    """Return where a term occurs as a whole word, without repeating the term."""
    if not terms:
        return []
    words = "|".join(re.escape(term) for term in sorted(terms))
    pattern = re.compile(rf"(?<![\w-])(?:{words})(?![\w-])", re.IGNORECASE)
    return [
        f"{kind} {'(name hidden)' if pattern.search(path) else path}".rstrip()
        for kind, path, text in objects
        if pattern.search(path) or pattern.search(text)
    ]
