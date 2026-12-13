"""predict db import-sqlite: copy the old SQLite record stores (~/.predict/history.db, upcoming.db, paper.db) into
the Postgres Database, once. Ids are kept, so bet → snapshot → Prediction links still hold. Refuses when any target
table already has rows; caches (cache/http.db, fits, Team News) are not records and are left alone.
"""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from rich.console import Console

from predict.db import Database
from predict.errors import Stop

# (sqlite file, table, columns); in foreign-key order
TABLES: list[tuple[str, str, list[str]]] = [
    ("history.db", "predictions", "id competition home away kickoff made_at body".split()),
    ("upcoming.db", "upcoming_matches", (
        "id source source_match_id competition season round stage kickoff kickoff_provisional home away"
        " home_source away_source venue scraped_at").split()),
    ("paper.db", "paper_accounts", "id strategy_id headline start_inr created_at bust_at".split()),
    ("paper.db", "odds_snapshots", "id fixture_id time_point fetched_at updated_at body".split()),
    ("paper.db", "model_snapshots", "id match_key time_point made_at probs nudge second_opinion prediction_id".split()),
    ("paper.db", "paper_bets", (
        "id account_id match_key fixture_id time_point market answer price bookmaker price_age_s prob edge stake"
        " model_snapshot_id odds_snapshot_id placed_at replay status payout closing_price settled_at").split()),
    ("paper.db", "bet_legs", "bet_id position match_key fixture_id market answer price status".split()),
    ("paper.db", "tp_runs", "match_key time_point fixture_id odds_snapshot_id model_snapshot_id at".split()),
    ("paper.db", "missed", "id account_id match_key time_point reason detail at".split()),
    ("paper.db", "api_calls", "day endpoint priority at".split()),
]  # fmt: skip

_CAST = {
    **dict.fromkeys(["kickoff", "made_at", "scraped_at", "created_at", "bust_at", "fetched_at", "updated_at"],
                    "timestamptz"),
    **dict.fromkeys(["placed_at", "settled_at", "at"], "timestamptz"),
    **dict.fromkeys(["body", "probs", "nudge", "second_opinion"], "jsonb"),
    "day": "date",
}  # fmt: skip
_BOOL = {"kickoff_provisional", "replay"}


def import_sqlite(db: Database, home: Path) -> dict[str, int]:
    """Copy every table in one transaction; returns rows copied per table."""
    counts: dict[str, int] = {}
    with db.connect() as conn:
        for _, table, _ in TABLES:
            if conn.execute(f"SELECT EXISTS (SELECT FROM {table})").fetchone()[0]:
                raise Stop(f"{table} already has rows: import-sqlite only fills an empty database")
        for filename, table, cols in TABLES:
            path = home / filename
            if not path.exists():
                counts[table] = 0
                continue
            with closing(sqlite3.connect(path)) as src:
                if not src.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                    counts[table] = 0
                    continue
                rows = src.execute(f"SELECT {', '.join(cols)} FROM {table}").fetchall()
            bools = [i for i, c in enumerate(cols) if c in _BOOL]
            rows = [tuple(bool(v) if i in bools and v is not None else v for i, v in enumerate(r)) for r in rows]
            values = ", ".join(f"%s::{_CAST[c]}" if c in _CAST else "%s" for c in cols)
            with conn.cursor() as cur:
                cur.executemany(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({values})", rows)
            if "id" in cols:
                conn.execute(
                    f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), COALESCE(MAX(id), 1), MAX(id) IS NOT NULL)"
                    f" FROM {table}"
                )
            counts[table] = len(rows)
    return counts


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="predict db", description="The Postgres Database.")
    sub = p.add_subparsers(dest="cmd", required=True)
    imp = sub.add_parser("import-sqlite", help="copy ~/.predict/*.db records into an empty Database, once")
    imp.add_argument("--home", type=Path, default=Path.home() / ".predict")
    args = p.parse_args(argv)
    out, err = Console(), Console(stderr=True)
    try:
        from predict.db import shared_database

        counts = import_sqlite(shared_database(), args.home)
    except Stop as exc:
        err.print(f"[red]{exc}[/red]")
        return 1
    for table, n in counts.items():
        out.print(f"{table}: {n}")
    return 0
