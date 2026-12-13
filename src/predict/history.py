"""history: the Prediction History, table `predictions` in the Postgres Database (spec §12). Append-only.

CONTRACT (other modules build against this; implement behind it):
"""

from datetime import date
from typing import Literal

from predict.db import Database
from predict.schema import Prediction

_ORDER = {"made_at": "made_at DESC, id DESC", "kickoff": "kickoff DESC, made_at DESC, id DESC"}


def _filters(team: str | None, competition: str | None) -> tuple[str, tuple]:
    clauses, params = [], []
    if team is not None:
        clauses.append("(home = %s OR away = %s)")
        params += [team, team]
    if competition is not None:
        clauses.append("competition = %s")
        params.append(competition)
    return (" WHERE " + " AND ".join(clauses) if clauses else ""), tuple(params)


class History:
    def __init__(self, db: Database) -> None:
        self._db = db

    def save(self, doc: Prediction) -> Prediction:
        """Append a row; returns the document with its new `id`."""
        match = doc.match
        with self._db.connect() as conn:
            (new_id,) = conn.execute(
                "INSERT INTO predictions (competition, home, away, kickoff, made_at, body)"
                " VALUES (%s, %s, %s, %s, %s, '{}') RETURNING id",
                (match.competition, match.home, match.away, match.kickoff, doc.made_at),
            ).fetchone()
            saved = doc.model_copy(update={"id": new_id})
            conn.execute("UPDATE predictions SET body = %s::jsonb WHERE id = %s", (saved.model_dump_json(), new_id))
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
        sql = f"SELECT body::text FROM predictions{where} ORDER BY {_ORDER[order]} LIMIT %s OFFSET %s"
        with self._db.connect() as conn:
            rows = conn.execute(sql, (*params, limit, offset)).fetchall()
        return [Prediction.model_validate_json(body) for (body,) in rows]

    def count(self, team: str | None = None, *, competition: str | None = None) -> int:
        where, params = _filters(team, competition)
        with self._db.connect() as conn:
            return conn.execute(f"SELECT COUNT(*) FROM predictions{where}", params).fetchone()[0]

    def match_runs(self, first_day: date, last_day: date) -> dict[tuple[str, str, date], tuple[int, int]]:
        """(home, away, kickoff date UTC) -> (latest Prediction id by made_at, number of Predictions), for Matches
        kicking off from `first_day` to `last_day` inclusive."""
        sql = (
            "SELECT home, away, (kickoff AT TIME ZONE 'UTC')::date AS day, id FROM predictions"
            " WHERE (kickoff AT TIME ZONE 'UTC')::date BETWEEN %s AND %s ORDER BY made_at, id"
        )
        out: dict[tuple[str, str, date], tuple[int, int]] = {}
        with self._db.connect() as conn:
            for home, away, day, pid in conn.execute(sql, (first_day, last_day)):
                key = (home, away, day)
                out[key] = (pid, out.get(key, (0, 0))[1] + 1)
        return out

    def get(self, id: int) -> Prediction | None:
        with self._db.connect() as conn:
            row = conn.execute("SELECT body::text FROM predictions WHERE id = %s", (id,)).fetchone()
        return None if row is None else Prediction.model_validate_json(row[0])
