"""store: paper.db, SQLite at ~/.predict/paper.db: Paper Accounts, odds and Model Snapshots, Paper Bets, Missed.

Bankrolls are never stored: Bankroll = start − Σ Stakes + Σ payouts of settled bets; free Bankroll also takes open
Stakes out. Re-placing the same bet (account, Match, Time Point, answer, replay) is ignored, so re-runs are safe.
"""

import json
import sqlite3
from collections.abc import Iterable, Mapping
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from predict.paper.strategy import Strategy, TimePoint

START_INR = 10_000

_SCHEMA = """
CREATE TABLE IF NOT EXISTS paper_accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    strategy_id TEXT NOT NULL UNIQUE,
    headline TEXT,
    start_inr INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    bust_at TEXT
);
CREATE TABLE IF NOT EXISTS odds_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fixture_id INTEGER NOT NULL,
    time_point TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    updated_at TEXT,
    body TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS odds_fixture ON odds_snapshots (fixture_id, fetched_at);
CREATE TABLE IF NOT EXISTS model_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    match_key TEXT NOT NULL,
    time_point TEXT NOT NULL,
    made_at TEXT NOT NULL,
    probs TEXT NOT NULL,
    nudge TEXT NOT NULL,
    second_opinion TEXT NOT NULL,
    prediction_id INTEGER
);
CREATE INDEX IF NOT EXISTS model_match ON model_snapshots (match_key, time_point);
CREATE TABLE IF NOT EXISTS paper_bets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER NOT NULL REFERENCES paper_accounts (id),
    match_key TEXT NOT NULL,
    fixture_id INTEGER,
    time_point TEXT NOT NULL,
    market TEXT NOT NULL,
    answer TEXT NOT NULL,
    price REAL NOT NULL,
    bookmaker TEXT NOT NULL,
    price_age_s INTEGER,
    prob REAL,
    edge REAL,
    stake INTEGER NOT NULL,
    model_snapshot_id INTEGER,
    odds_snapshot_id INTEGER,
    placed_at TEXT NOT NULL,
    replay INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'open',
    payout INTEGER,
    closing_price REAL,
    settled_at TEXT,
    UNIQUE (account_id, match_key, time_point, market, answer, replay)
);
CREATE INDEX IF NOT EXISTS bets_status ON paper_bets (status);
CREATE TABLE IF NOT EXISTS bet_legs (
    bet_id INTEGER NOT NULL REFERENCES paper_bets (id),
    position INTEGER NOT NULL,
    match_key TEXT NOT NULL,
    fixture_id INTEGER,
    market TEXT NOT NULL,
    answer TEXT NOT NULL,
    price REAL NOT NULL,
    status TEXT,
    PRIMARY KEY (bet_id, position)
);
CREATE TABLE IF NOT EXISTS tp_runs (
    match_key TEXT NOT NULL,
    time_point TEXT NOT NULL,
    fixture_id INTEGER,
    odds_snapshot_id INTEGER,
    model_snapshot_id INTEGER,
    at TEXT NOT NULL,
    PRIMARY KEY (match_key, time_point)
);
CREATE TABLE IF NOT EXISTS missed (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id INTEGER,
    match_key TEXT NOT NULL,
    time_point TEXT NOT NULL,
    reason TEXT NOT NULL,
    detail TEXT,
    at TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class Account:
    id: int
    strategy_id: str
    headline: str | None
    start: int
    created_at: datetime
    bust_at: datetime | None


@dataclass(frozen=True)
class Leg:
    match_key: str
    fixture_id: int | None
    market: str
    answer: str
    price: float
    status: str | None = None  # won | lost | void, once settled


@dataclass(frozen=True)
class Bet:
    account_id: int
    match_key: str
    fixture_id: int | None
    time_point: TimePoint
    market: str  # "accumulator" for an Accumulator, whose answers are its `legs`
    answer: str
    price: float
    bookmaker: str
    price_age_s: int | None
    prob: float | None
    edge: float | None
    stake: int
    placed_at: datetime
    model_snapshot_id: int | None = None
    odds_snapshot_id: int | None = None
    replay: bool = False
    legs: tuple[Leg, ...] = ()
    id: int | None = None
    status: str = "open"
    payout: int | None = None
    closing_price: float | None = None
    settled_at: datetime | None = None


@dataclass(frozen=True)
class OddsSnapshotRow:
    id: int
    fixture_id: int
    time_point: TimePoint
    fetched_at: datetime
    updated_at: datetime | None
    body: Any


@dataclass(frozen=True)
class ModelSnapshotRow:
    id: int
    match_key: str
    time_point: TimePoint
    made_at: datetime
    probs: dict[tuple[str, str], float]
    nudge: tuple[float, float]
    second_opinion: dict[str, str] = field(default_factory=dict)
    prediction_id: int | None = None


@dataclass(frozen=True)
class RunRow:
    match_key: str
    time_point: TimePoint
    fixture_id: int | None
    odds_snapshot_id: int | None
    model_snapshot_id: int | None
    at: datetime


@dataclass(frozen=True)
class MissedRow:
    account_id: int | None
    match_key: str
    time_point: TimePoint
    reason: str
    detail: str | None
    at: datetime


def match_key(competition: str, home: str, away: str, kickoff: datetime) -> str:
    return f"{competition}|{home}|{away}|{_iso(kickoff)}"


class PaperStore:
    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self._path)
        db.execute("PRAGMA foreign_keys = ON")
        return db

    # --- accounts ---

    def seed(self, strategies: Iterable[Strategy], *, now: datetime, start: int = START_INR) -> int:
        """One Paper Account per Strategy not yet seeded; returns how many were added."""
        with closing(self._connect()) as db, db:
            before = db.total_changes
            db.executemany(
                "INSERT OR IGNORE INTO paper_accounts (strategy_id, headline, start_inr, created_at)"
                " VALUES (?, ?, ?, ?)",
                [(s.id, s.headline, start, _iso(now)) for s in strategies],
            )
            return db.total_changes - before

    def accounts(self) -> list[Account]:
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT id, strategy_id, headline, start_inr, created_at, bust_at FROM paper_accounts ORDER BY id"
            ).fetchall()
        return [Account(r[0], r[1], r[2], r[3], _dt(r[4]), _opt_dt(r[5])) for r in rows]

    def mark_bust(self, account_id: int, *, at: datetime) -> None:
        with closing(self._connect()) as db, db:
            db.execute("UPDATE paper_accounts SET bust_at = ? WHERE id = ? AND bust_at IS NULL", (_iso(at), account_id))

    # --- money ---

    def bankroll(self, account_id: int, *, replay: bool = False) -> int:
        """start − Σ Stakes + Σ payouts, counting open Stakes as still held. `replay`: the Replay bets' Bankroll
        instead of the live one (the two never mix)."""
        return self._money(account_id, include_open=False, replay=replay)

    def free_bankroll(self, account_id: int, *, replay: bool = False) -> int:
        """Bankroll minus the Stakes of open bets: what a new Stake can come from."""
        return self._money(account_id, include_open=True, replay=replay)

    def _money(self, account_id: int, *, include_open: bool, replay: bool) -> int:
        sql = (
            "SELECT a.start_inr,"
            " COALESCE(SUM(CASE WHEN b.status != 'open' THEN b.payout - b.stake END), 0),"
            " COALESCE(SUM(CASE WHEN b.status = 'open' THEN b.stake END), 0)"
            " FROM paper_accounts a LEFT JOIN paper_bets b ON b.account_id = a.id AND b.replay = ?"
            " WHERE a.id = ? GROUP BY a.id"
        )
        with closing(self._connect()) as db:
            start, settled, open_stakes = db.execute(sql, (int(replay), account_id)).fetchone()
        return start + settled - (open_stakes if include_open else 0)

    def open_count(self, account_id: int, *, replay: bool = False) -> int:
        with closing(self._connect()) as db:
            return db.execute(
                "SELECT COUNT(*) FROM paper_bets WHERE account_id = ? AND status = 'open' AND replay = ?",
                (account_id, int(replay)),
            ).fetchone()[0]

    # --- bets ---

    def place(self, bet: Bet) -> int | None:
        """Store a Paper Bet; None when the same bet was already placed."""
        with closing(self._connect()) as db, db:
            cursor = db.execute(
                "INSERT OR IGNORE INTO paper_bets (account_id, match_key, fixture_id, time_point, market, answer,"
                " price,"
                " bookmaker, price_age_s, prob, edge, stake, model_snapshot_id, odds_snapshot_id, placed_at, replay)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    bet.account_id,
                    bet.match_key,
                    bet.fixture_id,
                    bet.time_point.value,
                    bet.market,
                    bet.answer,
                    bet.price,
                    bet.bookmaker,
                    bet.price_age_s,
                    bet.prob,
                    bet.edge,
                    bet.stake,
                    bet.model_snapshot_id,
                    bet.odds_snapshot_id,
                    _iso(bet.placed_at),
                    int(bet.replay),
                ),
            )
            if cursor.rowcount == 0:
                return None
            bet_id = cursor.lastrowid
            db.executemany(
                "INSERT INTO bet_legs (bet_id, position, match_key, fixture_id, market, answer, price)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(bet_id, i, g.match_key, g.fixture_id, g.market, g.answer, g.price) for i, g in enumerate(bet.legs)],
            )
            return bet_id

    def settle(
        self,
        bet_id: int,
        status: str,
        *,
        payout: int,
        settled_at: datetime,
        closing_price: float | None,
        leg_statuses: Mapping[int, str] | None = None,
    ) -> None:
        with closing(self._connect()) as db, db:
            db.execute(
                "UPDATE paper_bets SET status = ?, payout = ?, settled_at = ?, closing_price = ? WHERE id = ?",
                (status, payout, _iso(settled_at), closing_price, bet_id),
            )
            for position, leg_status in (leg_statuses or {}).items():
                db.execute(
                    "UPDATE bet_legs SET status = ? WHERE bet_id = ? AND position = ?", (leg_status, bet_id, position)
                )

    def bets(self, account_id: int | None = None, *, status: str | None = None) -> list[Bet]:
        clauses, params = [], []
        if account_id is not None:
            clauses.append("account_id = ?")
            params.append(account_id)
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with closing(self._connect()) as db:
            rows = db.execute(f"SELECT {_BET_COLUMNS} FROM paper_bets{where} ORDER BY placed_at, id", params).fetchall()
            legs: dict[int, list[Leg]] = {}
            for r in db.execute(
                "SELECT bet_id, match_key, fixture_id, market, answer, price, status FROM bet_legs"
                " ORDER BY bet_id, position"
            ):
                legs.setdefault(r[0], []).append(Leg(*r[1:]))
        return [_bet(r, tuple(legs.get(r[0], ()))) for r in rows]

    # --- snapshots ---

    def save_odds(
        self, *, fixture_id: int, time_point: TimePoint, fetched_at: datetime, updated_at: datetime | None, body: Any
    ) -> int:
        with closing(self._connect()) as db, db:
            return db.execute(
                "INSERT INTO odds_snapshots (fixture_id, time_point, fetched_at, updated_at, body)"
                " VALUES (?, ?, ?, ?, ?)",
                (fixture_id, time_point.value, _iso(fetched_at), _opt_iso(updated_at), json.dumps(body)),
            ).lastrowid

    def snapshot_at(self, fixture_id: int, deadline: datetime) -> OddsSnapshotRow | None:
        """The latest snapshot of the fixture fetched at or before `deadline`: never one from after it."""
        rows = self.odds_snapshots(fixture_id, until=deadline)
        return rows[-1] if rows else None

    def odds_snapshots(self, fixture_id: int | None = None, *, until: datetime | None = None) -> list[OddsSnapshotRow]:
        clauses, params = [], []
        if fixture_id is not None:
            clauses.append("fixture_id = ?")
            params.append(fixture_id)
        if until is not None:
            clauses.append("fetched_at <= ?")
            params.append(_iso(until))
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT id, fixture_id, time_point, fetched_at, updated_at, body FROM odds_snapshots"
                f"{where} ORDER BY fetched_at, id",
                params,
            ).fetchall()
        return [OddsSnapshotRow(r[0], r[1], TimePoint(r[2]), _dt(r[3]), _opt_dt(r[4]), json.loads(r[5])) for r in rows]

    def save_model(
        self,
        *,
        match_key: str,
        time_point: TimePoint,
        made_at: datetime,
        probs: Mapping[tuple[str, str], float],
        nudge: tuple[float, float],
        second_opinion: Mapping[str, str] | None = None,
        prediction_id: int | None = None,
    ) -> int:
        with closing(self._connect()) as db, db:
            return db.execute(
                "INSERT INTO model_snapshots"
                " (match_key, time_point, made_at, probs, nudge, second_opinion, prediction_id)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    match_key,
                    time_point.value,
                    _iso(made_at),
                    json.dumps([[m, a, p] for (m, a), p in probs.items()]),
                    json.dumps(list(nudge)),
                    json.dumps(dict(second_opinion or {})),
                    prediction_id,
                ),
            ).lastrowid

    def model(self, match_key: str, time_point: TimePoint) -> ModelSnapshotRow | None:
        """The latest Model Snapshot of a Match at a Time Point."""
        with closing(self._connect()) as db:
            r = db.execute(
                "SELECT id, match_key, time_point, made_at, probs, nudge, second_opinion, prediction_id"
                " FROM model_snapshots WHERE match_key = ? AND time_point = ? ORDER BY made_at DESC, id DESC LIMIT 1",
                (match_key, time_point.value),
            ).fetchone()
        if r is None:
            return None
        probs = {(m, a): p for m, a, p in json.loads(r[4])}
        return ModelSnapshotRow(
            r[0], r[1], TimePoint(r[2]), _dt(r[3]), probs, tuple(json.loads(r[5])), json.loads(r[6]), r[7]
        )

    # --- Time Point runs ---

    def record_run(
        self,
        match_key: str,
        time_point: TimePoint,
        *,
        fixture_id: int | None,
        odds_snapshot_id: int | None,
        model_snapshot_id: int | None,
        at: datetime,
    ) -> None:
        with closing(self._connect()) as db, db:
            db.execute(
                "INSERT OR REPLACE INTO tp_runs"
                " (match_key, time_point, fixture_id, odds_snapshot_id, model_snapshot_id, at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (match_key, time_point.value, fixture_id, odds_snapshot_id, model_snapshot_id, _iso(at)),
            )

    def runs(self, *, since: datetime | None = None) -> list[RunRow]:
        where, params = ("", ()) if since is None else (" WHERE at >= ?", (_iso(since),))
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT match_key, time_point, fixture_id, odds_snapshot_id, model_snapshot_id, at FROM tp_runs"
                f"{where} ORDER BY at",
                params,
            ).fetchall()
        return [RunRow(r[0], TimePoint(r[1]), r[2], r[3], r[4], _dt(r[5])) for r in rows]

    def done(self) -> set[tuple[str, TimePoint]]:
        """Time Points finished: run, or Missed for the whole Match."""
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT match_key, time_point FROM tp_runs"
                " UNION SELECT match_key, time_point FROM missed WHERE account_id IS NULL"
            ).fetchall()
        return {(k, TimePoint(t)) for k, t in rows}

    def odds_snapshot(self, snapshot_id: int) -> OddsSnapshotRow | None:
        with closing(self._connect()) as db:
            r = db.execute(
                "SELECT id, fixture_id, time_point, fetched_at, updated_at, body FROM odds_snapshots WHERE id = ?",
                (snapshot_id,),
            ).fetchone()
        return (
            None
            if r is None
            else OddsSnapshotRow(r[0], r[1], TimePoint(r[2]), _dt(r[3]), _opt_dt(r[4]), json.loads(r[5]))
        )

    def model_snapshot(self, snapshot_id: int) -> ModelSnapshotRow | None:
        with closing(self._connect()) as db:
            r = db.execute(
                "SELECT id, match_key, time_point, made_at, probs, nudge, second_opinion, prediction_id"
                " FROM model_snapshots WHERE id = ?",
                (snapshot_id,),
            ).fetchone()
        return None if r is None else _model_row(r)

    # --- Missed ---

    def missed(
        self,
        match_key: str,
        time_point: TimePoint,
        reason: str,
        *,
        at: datetime,
        account_id: int | None = None,
        detail: str | None = None,
    ) -> None:
        with closing(self._connect()) as db, db:
            db.execute(
                "INSERT INTO missed (account_id, match_key, time_point, reason, detail, at) VALUES (?, ?, ?, ?, ?, ?)",
                (account_id, match_key, time_point.value, reason, detail, _iso(at)),
            )

    def missed_rows(self, *, since: datetime | None = None) -> list[MissedRow]:
        where, params = ("", ()) if since is None else (" WHERE at >= ?", (_iso(since),))
        with closing(self._connect()) as db:
            rows = db.execute(
                f"SELECT account_id, match_key, time_point, reason, detail, at FROM missed{where} ORDER BY at, id",
                params,
            ).fetchall()
        return [MissedRow(r[0], r[1], TimePoint(r[2]), r[3], r[4], _dt(r[5])) for r in rows]


_BET_COLUMNS = (
    "id, account_id, match_key, fixture_id, time_point, market, answer, price, bookmaker, price_age_s, prob, edge,"
    " stake, model_snapshot_id, odds_snapshot_id, placed_at, replay, status, payout, closing_price, settled_at"
)


def _bet(r: tuple, legs: tuple[Leg, ...]) -> Bet:
    return Bet(
        id=r[0],
        account_id=r[1],
        match_key=r[2],
        fixture_id=r[3],
        time_point=TimePoint(r[4]),
        market=r[5],
        answer=r[6],
        price=r[7],
        bookmaker=r[8],
        price_age_s=r[9],
        prob=r[10],
        edge=r[11],
        stake=r[12],
        model_snapshot_id=r[13],
        odds_snapshot_id=r[14],
        placed_at=_dt(r[15]),
        replay=bool(r[16]),
        status=r[17],
        payout=r[18],
        closing_price=r[19],
        settled_at=_opt_dt(r[20]),
        legs=legs,
    )


def _model_row(r: tuple) -> ModelSnapshotRow:
    probs = {(m, a): p for m, a, p in json.loads(r[4])}
    return ModelSnapshotRow(
        r[0], r[1], TimePoint(r[2]), _dt(r[3]), probs, tuple(json.loads(r[5])), json.loads(r[6]), r[7]
    )


def _iso(t: datetime) -> str:
    return t.astimezone(UTC).isoformat()


def _opt_iso(t: datetime | None) -> str | None:
    return None if t is None else _iso(t)


def _dt(s: str) -> datetime:
    return datetime.fromisoformat(s)


def _opt_dt(s: str | None) -> datetime | None:
    return None if s is None else _dt(s)
