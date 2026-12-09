import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from predict.history import History
from predict.schema import Prediction

SAMPLE = Path(__file__).parent / "fixtures" / "prediction-v1.json"


def make(home="Arsenal FC", away="Real Madrid CF", made_at="2026-12-09T14:12:00Z", **match) -> Prediction:
    data = json.loads(SAMPLE.read_text())
    data["id"] = None
    data["made_at"] = made_at
    data["match"] |= {"home": home, "away": away, **match}
    return Prediction.model_validate(data)


@pytest.fixture
def history(tmp_path) -> History:
    return History(tmp_path / "nested" / "history.db")


def test_creates_parent_dir_and_file(tmp_path):
    path = tmp_path / "a" / "b" / "history.db"
    History(path)
    assert path.exists()


def test_save_assigns_id_and_get_returns_it(history):
    saved = history.save(make())
    assert saved.id is not None
    got = history.get(saved.id)
    assert got == saved
    assert got.id == saved.id  # id lives in the body too


def test_save_ignores_incoming_id_and_always_appends(history):
    first = history.save(make())
    second = history.save(first)  # re-saving a saved doc is a new row, not an edit
    assert second.id != first.id
    assert len(history.list()) == 2
    assert history.get(first.id) == first


def test_get_missing_is_none(history):
    assert history.get(999) is None


def test_list_newest_first_by_made_at_then_id(history):
    old = history.save(make(made_at="2026-12-01T10:00:00Z"))
    new_a = history.save(make(made_at="2026-12-09T10:00:00Z"))
    new_b = history.save(make(made_at="2026-12-09T10:00:00Z"))
    mid = history.save(make(made_at="2026-12-05T10:00:00Z"))
    assert [d.id for d in history.list()] == [new_b.id, new_a.id, mid.id, old.id]


def test_list_orders_made_at_across_timezones(history):
    # 12:00+02:00 is 10:00Z, earlier than 11:00Z
    early = history.save(make(made_at="2026-12-09T12:00:00+02:00"))
    late = history.save(make(made_at="2026-12-09T11:00:00Z"))
    assert [d.id for d in history.list()] == [late.id, early.id]


def test_list_limit(history):
    start = datetime(2026, 12, 1, tzinfo=UTC)
    for i in range(5):
        history.save(make(made_at=(start + timedelta(hours=i)).isoformat()))
    assert len(history.list(limit=3)) == 3
    assert len(history.list()) == 5


def test_list_filters_on_home_or_away_exact(history):
    a = history.save(make("Arsenal FC", "Real Madrid CF"))
    b = history.save(make("Chelsea FC", "Arsenal FC"))
    history.save(make("Chelsea FC", "Liverpool FC"))
    assert {d.id for d in history.list(team="Arsenal FC")} == {a.id, b.id}
    assert history.list(team="Arsenal") == []


def test_columns_are_written(history, tmp_path):
    saved = history.save(make())
    row = (
        sqlite3.connect(tmp_path / "nested" / "history.db")
        .execute("SELECT id, competition, home, away, kickoff, made_at, body FROM predictions")
        .fetchone()
    )
    assert row[0] == saved.id
    assert row[1:4] == ("champions_league", "Arsenal FC", "Real Madrid CF")
    assert row[4].startswith("2026-12-10T20:00:00")
    assert row[5].startswith("2026-12-09T14:12:00")
    assert json.loads(row[6])["id"] == saved.id


def test_persists_across_instances(tmp_path):
    path = tmp_path / "h.db"
    saved = History(path).save(make())
    assert History(path).get(saved.id) == saved


def test_list_filters_by_competition_pages_and_counts(history):
    for i in range(5):
        history.save(make(made_at=f"2026-12-0{i + 1}T10:00:00Z"))
    history.save(make(home="Chelsea FC", away="Arsenal FC", competition="premier_league"))
    assert history.count() == 6
    assert history.count(competition="premier_league") == 1
    assert history.count(team="Arsenal FC") == 6 and history.count(team="Real Madrid CF") == 5
    page = history.list(limit=2, offset=1, competition="champions_league")
    assert [d.made_at.day for d in page] == [4, 3]
    assert len(history.list(team="Chelsea FC", limit=None)) == 1
    assert len(history.list(limit=None)) == 6


def test_list_orders_by_kickoff(history):
    late = history.save(make(kickoff="2026-12-20T20:00:00Z", made_at="2026-12-01T10:00:00Z"))
    early = history.save(make(kickoff="2026-12-10T20:00:00Z", made_at="2026-12-02T10:00:00Z"))
    assert [d.id for d in history.list(order="kickoff")] == [late.id, early.id]
    assert [d.id for d in history.list()] == [early.id, late.id]


def test_match_runs_keys_by_teams_and_kickoff_day(history):
    from datetime import date

    a1 = history.save(make(kickoff="2026-12-10T20:00:00Z", made_at="2026-12-09T10:00:00Z"))
    a2 = history.save(make(kickoff="2026-12-10T20:00:00Z", made_at="2026-12-09T12:00:00Z"))
    history.save(make(kickoff="2026-12-30T20:00:00Z"))
    runs = history.match_runs(date(2026, 12, 10), date(2026, 12, 11))
    assert runs == {("Arsenal FC", "Real Madrid CF", date(2026, 12, 10)): (a2.id, 2)}
    assert a1.id < a2.id
