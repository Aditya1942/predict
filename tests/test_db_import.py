import sqlite3
from contextlib import closing
from datetime import UTC, datetime

import pytest

from predict.db_import import import_sqlite
from predict.errors import Stop
from predict.paper.store import PaperStore
from predict.paper.strategy import HEADLINE

T0 = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)


def _sqlite(path, script: str) -> None:
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript(script)


def test_copies_rows_keeps_ids_and_carries_on_numbering(tmp_path, db):
    _sqlite(
        tmp_path / "paper.db",
        """
        CREATE TABLE paper_accounts (id INTEGER PRIMARY KEY, strategy_id TEXT, headline TEXT, start_inr INTEGER,
            created_at TEXT, bust_at TEXT);
        INSERT INTO paper_accounts VALUES (7, 'h1', 'H1', 10000, '2026-12-10T09:00:00+00:00', NULL);
        CREATE TABLE model_snapshots (id INTEGER PRIMARY KEY, match_key TEXT, time_point TEXT, made_at TEXT,
            probs TEXT, nudge TEXT, second_opinion TEXT, prediction_id INTEGER);
        INSERT INTO model_snapshots VALUES (3, 'm', 'T60M', '2026-12-10T09:00:00+00:00',
            '[["match_result", "home", 0.5]]', '[1.0, 1.1]', '{}', NULL);
        CREATE TABLE api_calls (day TEXT, endpoint TEXT, priority TEXT, at TEXT);
        INSERT INTO api_calls VALUES ('2026-12-10', 'odds', 'live', '2026-12-10T09:00:00+00:00');
        """,
    )
    counts = import_sqlite(db, tmp_path)
    assert (counts["paper_accounts"], counts["model_snapshots"], counts["api_calls"], counts["predictions"]) == (
        1,
        1,
        1,
        0,
    )
    store = PaperStore(db)
    [account] = store.accounts()
    assert (account.id, account.strategy_id, account.created_at) == (7, "h1", T0)
    snapshot = store.model_snapshot(3)
    assert snapshot.probs == {("match_result", "home"): 0.5} and snapshot.nudge == (1.0, 1.1)
    store.seed([HEADLINE[0]], now=T0)
    assert [a.id for a in store.accounts()] == [7, 8]


def test_refuses_a_database_that_already_has_rows(tmp_path, db):
    PaperStore(db).seed([HEADLINE[0]], now=T0)
    with pytest.raises(Stop, match="already has rows"):
        import_sqlite(db, tmp_path)
