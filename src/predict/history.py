"""history: the Prediction History, SQLite at ~/.predict/history.db (spec §12). Append-only.

CONTRACT (other modules build against this; implement behind it):
"""

import sqlite3
from contextlib import closing
from datetime import UTC, date
from pathlib import Path
from typing import Literal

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


_ORDER = {"made_at": "made_at DESC, id DESC", "kickoff": "kickoff DESC, made_at DESC, id DESC"}


def _filters(team: str | None, competition: str | None) -> tuple[str, tuple]:
    clauses, params = [], []
    if team is not None:
        clauses.append("(home = ? OR away = ?)")
        params += [team, team]
    if competition is not None:
        clauses.append("competition = ?")
        params.append(competition)
    return (" WHERE " + " AND ".join(clauses) if clauses else ""), tuple(params)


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

    def list(
        self,
        team: str | None = None,
        limit: int | None = 20,
        *,
        competition: str | None = None,
        offset: int = 0,
        order: Literal["made_at", "kickoff"] = "made_at",
    ) -> list[Prediction]:
        """Newest first by `order`. `team` is a canonical name matched against home or away; `competition` is the
        document's slug (e.g. "premier_league"). `limit` None means all."""
        where, params = _filters(team, competition)
        sql = f"SELECT body FROM predictions{where} ORDER BY {_ORDER[order]} LIMIT ? OFFSET ?"
        with closing(self._connect()) as db:
            rows = db.execute(sql, (*params, -1 if limit is None else limit, offset)).fetchall()
        return [Prediction.model_validate_json(body) for (body,) in rows]

    def count(self, team: str | None = None, *, competition: str | None = None) -> int:
        where, params = _filters(team, competition)
        with closing(self._connect()) as db:
            return db.execute(f"SELECT COUNT(*) FROM predictions{where}", params).fetchone()[0]

    def match_runs(self, first_day: date, last_day: date) -> dict[tuple[str, str, date], tuple[int, int]]:
        """(home, away, kickoff date UTC) -> (latest Prediction id by made_at, number of Predictions), for Matches
        kicking off from `first_day` to `last_day` inclusive."""
        sql = (
            "SELECT home, away, substr(kickoff, 1, 10) AS day, id FROM predictions"
            " WHERE substr(kickoff, 1, 10) BETWEEN ? AND ? ORDER BY made_at, id"
        )
        out: dict[tuple[str, str, date], tuple[int, int]] = {}
        with closing(self._connect()) as db:
            for home, away, day, pid in db.execute(sql, (first_day.isoformat(), last_day.isoformat())):
                key = (home, away, date.fromisoformat(day))
                out[key] = (pid, out.get(key, (0, 0))[1] + 1)
        return out

    def get(self, id: int) -> Prediction | None:
        with closing(self._connect()) as db:
            row = db.execute("SELECT body FROM predictions WHERE id = ?", (id,)).fetchone()
        return None if row is None else Prediction.model_validate_json(row[0])
