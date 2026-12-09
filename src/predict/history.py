"""history: the Prediction History, SQLite at ~/.predict/history.db (spec §12). Append-only.

CONTRACT (other modules build against this; implement behind it):
"""

import sqlite3
from contextlib import closing
from datetime import UTC
from pathlib import Path

from predict.schema import Prediction

_SCHEMA = """
CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    competition TEXT NOT NULL,
    home TEXT NOT NULL,
    away TEXT NOT NULL,
    kickoff TEXT NOT NULL,
    made_at TEXT NOT NULL,
    body TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS predictions_made_at ON predictions (made_at);
CREATE INDEX IF NOT EXISTS predictions_match ON predictions (competition, home, away, kickoff);
"""


class History:
    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path)

    def save(self, doc: Prediction) -> Prediction:
        """Append a row; returns the document with its new `id`."""
        match = doc.match
        with closing(self._connect()) as db, db:
            # made_at/kickoff stored as UTC ISO so text order is time order
            cursor = db.execute(
                "INSERT INTO predictions (competition, home, away, kickoff, made_at, body) VALUES (?, ?, ?, ?, ?, '')",
                (
                    match.competition,
                    match.home,
                    match.away,
                    match.kickoff.astimezone(UTC).isoformat(),
                    doc.made_at.astimezone(UTC).isoformat(),
                ),
            )
            saved = doc.model_copy(update={"id": cursor.lastrowid})
            db.execute("UPDATE predictions SET body = ? WHERE id = ?", (saved.model_dump_json(), saved.id))
        return saved

    def list(self, team: str | None = None, limit: int = 20) -> list[Prediction]:
        """Newest first. `team` is a canonical name matched against home or away."""
        sql = "SELECT body FROM predictions"
        params: tuple = ()
        if team is not None:
            sql += " WHERE home = ? OR away = ?"
            params = (team, team)
        sql += " ORDER BY made_at DESC, id DESC LIMIT ?"
        with closing(self._connect()) as db:
            rows = db.execute(sql, (*params, limit)).fetchall()
        return [Prediction.model_validate_json(body) for (body,) in rows]

    def get(self, id: int) -> Prediction | None:
        with closing(self._connect()) as db:
            row = db.execute("SELECT body FROM predictions WHERE id = ?", (id,)).fetchone()
        return None if row is None else Prediction.model_validate_json(row[0])
