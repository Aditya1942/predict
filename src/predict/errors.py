"""Stop conditions (spec §4). Everything else is a `schema.Warning` value, never an exception."""


class Stop(Exception):
    """A stop condition: the CLI prints `str(exc)` as one line and saves nothing.

    Each module raises its own subclass (e.g. `find.MatchNotFound`); the message must stand alone for the user.
    """
