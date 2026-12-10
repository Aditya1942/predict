from datetime import timedelta

from predict.paper.daemon import Daemon
from predict.paper.strategy import HEADLINE, TimePoint
from predict.upcoming import UpcomingMatch, UpcomingStore
from tests.paper.test_engine import KO, World


def _upcoming(tmp_path, *, provisional=False) -> UpcomingStore:
    store = UpcomingStore(tmp_path / "upcoming.db")
    m = UpcomingMatch(
        "1", "PL", "2026-27", 16, None, KO, provisional, "Arsenal FC", "Chelsea FC", "Arsenal", "Chelsea", None
    )
    store.replace_competition("PL", [m], KO - timedelta(days=2), KO)
    return store


def test_tick_runs_due_time_points_and_marks_skipped_ones_late(tmp_path):
    w = World(tmp_path, [HEADLINE[1]])
    m = w.match()
    syncs = []
    daemon = Daemon(
        engine=w.engine,
        store=w.store,
        upcoming=_upcoming(tmp_path),
        sync=lambda: syncs.append(1),
        now=lambda: w.clock[0],
    )
    w.at(KO - timedelta(minutes=58))
    daemon.tick()
    assert len(w.store.bets()) == 1  # T-60m ran
    assert {(r.time_point, r.reason) for r in w.store.missed_rows()} == {
        (TimePoint.T24H, "late"),
        (TimePoint.T3H, "late"),
    }
    assert syncs == [1] and (m.key, TimePoint.T60M) in w.store.done()
    daemon.tick()
    assert syncs == [1] and len(w.store.bets()) == 1  # one sync a day; nothing twice


def test_provisional_kickoffs_are_left_out(tmp_path):
    w = World(tmp_path, [HEADLINE[1]])
    daemon = Daemon(
        engine=w.engine,
        store=w.store,
        upcoming=_upcoming(tmp_path, provisional=True),
        sync=lambda: None,
        now=lambda: w.clock[0],
    )
    assert daemon.matches(KO - timedelta(hours=1)) == []
