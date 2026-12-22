"""Errors that are shown to the user without a traceback."""


class ActivityError(Exception):
    """An expected failure. The message never contains a repository name."""
