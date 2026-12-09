"""history: the Prediction History, SQLite at ~/.predict/history.db (spec §12). Append-only.

CONTRACT (other modules build against this; implement behind it):
"""

from pathlib import Path

from predict.schema import Prediction


class History:
    def __init__(self, path: Path | str) -> None:
        raise NotImplementedError

    def save(self, doc: Prediction) -> Prediction:
        """Append a row; returns the document with its new `id`."""
        raise NotImplementedError

    def list(self, team: str | None = None, limit: int = 20) -> list[Prediction]:
        """Newest first. `team` is a canonical name matched against home or away."""
        raise NotImplementedError

    def get(self, id: int) -> Prediction | None:
        raise NotImplementedError
