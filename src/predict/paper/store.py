"""store: Paper Betting tables in the Postgres Database: Paper Accounts, odds and Model Snapshots, Paper Bets, Missed.

Bankrolls are never stored: Bankroll = start − Σ Stakes + Σ payouts of settled bets; free Bankroll also takes open
Stakes out. Re-placing the same bet (account, Match, Time Point, answer, replay) is ignored, so re-runs are safe.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from psycopg.types.json import Jsonb

from predict.db import Database
from predict.paper.strategy import Strategy, TimePoint

START_INR = 10_000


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
    def __init__(self, db: Database) -> None:
        self._db = db

    # --- accounts ---

    def seed(self, strategies: Iterable[Strategy], *, now: datetime, start: int = START_INR) -> int:
        """One Paper Account per Strategy not yet seeded; returns how many were added."""
        listed = list(strategies)
        with self._db.connect() as conn:
            return conn.execute(
                "INSERT INTO paper_accounts (strategy_id, headline, start_inr, created_at)"
                " SELECT s, h, %s, %s FROM unnest(%s::text[], %s::text[]) WITH ORDINALITY AS t (s, h, n)"
                " ORDER BY n ON CONFLICT (strategy_id) DO NOTHING",
                (start, now, [s.id for s in listed], [s.headline for s in listed]),
            ).rowcount

    def accounts(self) -> list[Account]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT id, strategy_id, headline, start_inr, created_at, bust_at FROM paper_accounts ORDER BY id"
            ).fetchall()
        return [Account(*r) for r in rows]

    def mark_bust(self, account_id: int, *, at: datetime) -> None:
        with self._db.connect() as conn:
            conn.execute("UPDATE paper_accounts SET bust_at = %s WHERE id = %s AND bust_at IS NULL", (at, account_id))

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
            " FROM paper_accounts a LEFT JOIN paper_bets b ON b.account_id = a.id AND b.replay = %s"
            " WHERE a.id = %s GROUP BY a.id"
        )
        with self._db.connect() as conn:
            start, settled, open_stakes = conn.execute(sql, (replay, account_id)).fetchone()
        return int(start + settled - (open_stakes if include_open else 0))

    def open_count(self, account_id: int, *, replay: bool = False) -> int:
        with self._db.connect() as conn:
            return conn.execute(
                "SELECT COUNT(*) FROM paper_bets WHERE account_id = %s AND status = 'open' AND replay = %s",
                (account_id, replay),
            ).fetchone()[0]

    # --- bets ---

    def place(self, bet: Bet) -> int | None:
        """Store a Paper Bet; None when the same bet was already placed."""
        with self._db.connect() as conn:
            row = conn.execute(
                "INSERT INTO paper_bets (account_id, match_key, fixture_id, time_point, market, answer, price,"
                " bookmaker, price_age_s, prob, edge, stake, model_snapshot_id, odds_snapshot_id, placed_at, replay)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
                " ON CONFLICT DO NOTHING RETURNING id",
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
                    bet.placed_at,
                    bet.replay,
                ),
            ).fetchone()
            if row is None:
                return None
            bet_id = row[0]
            if bet.legs:
                with conn.cursor() as cur:
                    cur.executemany(
                        "INSERT INTO bet_legs (bet_id, position, match_key, fixture_id, market, answer, price)"
                        " VALUES (%s, %s, %s, %s, %s, %s, %s)",
                        [
                            (bet_id, i, g.match_key, g.fixture_id, g.market, g.answer, g.price)
                            for i, g in enumerate(bet.legs)
                        ],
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
        with self._db.connect() as conn:
            conn.execute(
                "UPDATE paper_bets SET status = %s, payout = %s, settled_at = %s, closing_price = %s WHERE id = %s",
                (status, payout, settled_at, closing_price, bet_id),
            )
            for position, leg_status in (leg_statuses or {}).items():
                conn.execute(
                    "UPDATE bet_legs SET status = %s WHERE bet_id = %s AND position = %s",
                    (leg_status, bet_id, position),
                )

    def bets(self, account_id: int | None = None, *, status: str | None = None) -> list[Bet]:
        clauses, params = [], []
        if account_id is not None:
            clauses.append("account_id = %s")
            params.append(account_id)
        if status is not None:
            clauses.append("status = %s")
            params.append(status)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self._db.connect() as conn:
            rows = conn.execute(
                f"SELECT {_BET_COLUMNS} FROM paper_bets{where} ORDER BY placed_at, id", params
            ).fetchall()
            legs: dict[int, list[Leg]] = {}
            if rows:
                for r in conn.execute(
                    "SELECT bet_id, match_key, fixture_id, market, answer, price, status FROM bet_legs"
                    " WHERE bet_id = ANY(%s) ORDER BY bet_id, position",
                    ([r[0] for r in rows],),
                ):
                    legs.setdefault(r[0], []).append(Leg(*r[1:]))
        return [_bet(r, tuple(legs.get(r[0], ()))) for r in rows]

    # --- snapshots ---

    def save_odds(
        self, *, fixture_id: int, time_point: TimePoint, fetched_at: datetime, updated_at: datetime | None, body: Any
    ) -> int:
        with self._db.connect() as conn:
            return conn.execute(
                "INSERT INTO odds_snapshots (fixture_id, time_point, fetched_at, updated_at, body)"
                " VALUES (%s, %s, %s, %s, %s) RETURNING id",
                (fixture_id, time_point.value, fetched_at, updated_at, Jsonb(body)),
            ).fetchone()[0]

    def snapshot_at(self, fixture_id: int, deadline: datetime) -> OddsSnapshotRow | None:
        """The latest snapshot of the fixture fetched at or before `deadline`: never one from after it."""
        rows = self.odds_snapshots(fixture_id, until=deadline)
        return rows[-1] if rows else None

    def odds_snapshots(self, fixture_id: int | None = None, *, until: datetime | None = None) -> list[OddsSnapshotRow]:
        clauses, params = [], []
        if fixture_id is not None:
            clauses.append("fixture_id = %s")
            params.append(fixture_id)
        if until is not None:
            clauses.append("fetched_at <= %s")
            params.append(until)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self._db.connect() as conn:
            rows = conn.execute(
                f"SELECT {_ODDS_COLUMNS} FROM odds_snapshots{where} ORDER BY fetched_at, id", params
            ).fetchall()
        return [_odds_row(r) for r in rows]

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
        with self._db.connect() as conn:
            return conn.execute(
                "INSERT INTO model_snapshots"
                " (match_key, time_point, made_at, probs, nudge, second_opinion, prediction_id)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (
                    match_key,
                    time_point.value,
                    made_at,
                    Jsonb([[m, a, p] for (m, a), p in probs.items()]),
                    Jsonb(list(nudge)),
                    Jsonb(dict(second_opinion or {})),
                    prediction_id,
                ),
            ).fetchone()[0]

    def model(self, match_key: str, time_point: TimePoint) -> ModelSnapshotRow | None:
        """The latest Model Snapshot of a Match at a Time Point."""
        with self._db.connect() as conn:
            r = conn.execute(
                f"SELECT {_MODEL_COLUMNS} FROM model_snapshots WHERE match_key = %s AND time_point = %s"
                " ORDER BY made_at DESC, id DESC LIMIT 1",
                (match_key, time_point.value),
            ).fetchone()
        return None if r is None else _model_row(r)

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
        with self._db.connect() as conn:
            conn.execute(
                "INSERT INTO tp_runs (match_key, time_point, fixture_id, odds_snapshot_id, model_snapshot_id, at)"
                " VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (match_key, time_point) DO UPDATE SET"
                " fixture_id = excluded.fixture_id, odds_snapshot_id = excluded.odds_snapshot_id,"
                " model_snapshot_id = excluded.model_snapshot_id, at = excluded.at",
                (match_key, time_point.value, fixture_id, odds_snapshot_id, model_snapshot_id, at),
            )

    def runs(self, *, since: datetime | None = None) -> list[RunRow]:
        where, params = ("", ()) if since is None else (" WHERE at >= %s", (since,))
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT match_key, time_point, fixture_id, odds_snapshot_id, model_snapshot_id, at FROM tp_runs"
                f"{where} ORDER BY at",
                params,
            ).fetchall()
        return [RunRow(r[0], TimePoint(r[1]), r[2], r[3], r[4], r[5]) for r in rows]

    def done(self) -> set[tuple[str, TimePoint]]:
        """Time Points finished: run, or Missed for the whole Match."""
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT match_key, time_point FROM tp_runs"
                " UNION SELECT match_key, time_point FROM missed WHERE account_id IS NULL"
            ).fetchall()
        return {(k, TimePoint(t)) for k, t in rows}

    def odds_snapshot(self, snapshot_id: int) -> OddsSnapshotRow | None:
        with self._db.connect() as conn:
            r = conn.execute(f"SELECT {_ODDS_COLUMNS} FROM odds_snapshots WHERE id = %s", (snapshot_id,)).fetchone()
        return None if r is None else _odds_row(r)

    def model_snapshot(self, snapshot_id: int) -> ModelSnapshotRow | None:
        with self._db.connect() as conn:
            r = conn.execute(f"SELECT {_MODEL_COLUMNS} FROM model_snapshots WHERE id = %s", (snapshot_id,)).fetchone()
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
        with self._db.connect() as conn:
            conn.execute(
                "INSERT INTO missed (account_id, match_key, time_point, reason, detail, at)"
                " VALUES (%s, %s, %s, %s, %s, %s)",
                (account_id, match_key, time_point.value, reason, detail, at),
            )

    def missed_rows(self, *, since: datetime | None = None) -> list[MissedRow]:
        where, params = ("", ()) if since is None else (" WHERE at >= %s", (since,))
        with self._db.connect() as conn:
            rows = conn.execute(
                f"SELECT account_id, match_key, time_point, reason, detail, at FROM missed{where} ORDER BY at, id",
                params,
            ).fetchall()
        return [MissedRow(r[0], r[1], TimePoint(r[2]), r[3], r[4], r[5]) for r in rows]


_ODDS_COLUMNS = "id, fixture_id, time_point, fetched_at, updated_at, body"
_MODEL_COLUMNS = "id, match_key, time_point, made_at, probs, nudge, second_opinion, prediction_id"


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
        placed_at=r[15],
        replay=bool(r[16]),
        status=r[17],
        payout=r[18],
        closing_price=r[19],
        settled_at=r[20],
        legs=legs,
    )


def _odds_row(r: tuple) -> OddsSnapshotRow:
    return OddsSnapshotRow(r[0], r[1], TimePoint(r[2]), r[3], r[4], r[5])


def _model_row(r: tuple) -> ModelSnapshotRow:
    probs = {(m, a): p for m, a, p in r[4]}
    return ModelSnapshotRow(r[0], r[1], TimePoint(r[2]), r[3], probs, tuple(r[5]), r[6], r[7])


def _iso(t: datetime) -> str:
    return t.astimezone(UTC).isoformat()
