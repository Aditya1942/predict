from dataclasses import replace
from datetime import UTC, datetime, timedelta

from predict.paper.store import Bet, Leg, PaperStore
from predict.paper.strategy import HEADLINE, TimePoint

T0 = datetime(2026, 12, 12, 14, 0, tzinfo=UTC)
H1 = HEADLINE[0]


def _store(tmp_path) -> PaperStore:
    store = PaperStore(tmp_path / "paper.db")
    store.seed([H1], now=T0)
    return store


def _bet(account_id: int, *, answer=("match_result", "home"), stake=200, price=2.2, match_key="PL|A|B|x") -> Bet:
    return Bet(
        account_id=account_id,
        match_key=match_key,
        fixture_id=1,
        time_point=TimePoint.T60M,
        market=answer[0],
        answer=answer[1],
        price=price,
        bookmaker="1xBet",
        price_age_s=600,
        prob=0.5,
        edge=0.1,
        stake=stake,
        placed_at=T0,
    )


def test_seed_is_idempotent_and_creates_one_account_per_strategy(tmp_path):
    store = _store(tmp_path)
    store.seed([H1], now=T0 + timedelta(days=1))
    [account] = store.accounts()
    assert (account.strategy_id, account.start, account.headline) == (H1.id, 10_000, "H1")


def test_bankroll_counts_open_stakes_out_and_settlement_back(tmp_path):
    store = _store(tmp_path)
    [account] = store.accounts()
    won = store.place(_bet(account.id, stake=200, price=2.2))
    lost = store.place(_bet(account.id, answer=("total_goals_2_5", "over"), stake=100))
    store.place(_bet(account.id, answer=("total_goals_1_5", "over"), stake=50))  # stays open
    assert store.free_bankroll(account.id) == 9_650
    store.settle(won, "won", payout=440, settled_at=T0, closing_price=2.0)
    store.settle(lost, "lost", payout=0, settled_at=T0, closing_price=None)
    assert store.bankroll(account.id) == 10_140  # 10,000 + 240 − 100; the open 50 still counts in
    assert store.free_bankroll(account.id) == 10_090
    assert store.open_count(account.id) == 1


def test_placing_the_same_bet_twice_is_ignored(tmp_path):
    store = _store(tmp_path)
    [account] = store.accounts()
    assert store.place(_bet(account.id)) is not None
    assert store.place(_bet(account.id)) is None
    assert len(store.bets(account.id)) == 1


def test_accumulator_keeps_its_legs(tmp_path):
    store = _store(tmp_path)
    [account] = store.accounts()
    legs = [Leg(match_key=f"m{i}", fixture_id=i, market="match_result", answer="home", price=1.5) for i in range(3)]
    acca = replace(
        _bet(account.id, answer=("accumulator", "3"), price=3.375, match_key="acca|2026-12-12"), legs=tuple(legs)
    )
    bet_id = store.place(acca)
    [stored] = store.bets(account.id)
    assert stored.id == bet_id and [leg.fixture_id for leg in stored.legs] == [0, 1, 2]


def test_snapshot_at_never_returns_a_snapshot_fetched_after_the_deadline(tmp_path):
    store = _store(tmp_path)
    store.save_odds(fixture_id=7, time_point=TimePoint.T3H, fetched_at=T0, updated_at=T0, body={"a": 1})
    store.save_odds(
        fixture_id=7, time_point=TimePoint.T60M, fetched_at=T0 + timedelta(hours=2), updated_at=T0, body={"a": 2}
    )
    assert store.snapshot_at(7, T0 + timedelta(hours=1)).body == {"a": 1}
    assert store.snapshot_at(7, T0 - timedelta(minutes=1)) is None


def test_missed_and_bust_are_recorded(tmp_path):
    store = _store(tmp_path)
    [account] = store.accounts()
    store.missed("PL|A|B|x", TimePoint.T24H, "quota", at=T0)
    store.mark_bust(account.id, at=T0)
    assert [(m.reason, m.time_point) for m in store.missed_rows()] == [("quota", TimePoint.T24H)]
    assert store.accounts()[0].bust_at == T0


def test_done_covers_runs_and_match_level_missed_only(tmp_path):
    store = _store(tmp_path)
    [account] = store.accounts()
    store.record_run("m1", TimePoint.T60M, fixture_id=1, odds_snapshot_id=None, model_snapshot_id=None, at=T0)
    store.missed("m2", TimePoint.T3H, "quota", at=T0)
    store.missed("m3", TimePoint.T3H, "no_price", at=T0, account_id=account.id)  # one account only
    assert store.done() == {("m1", TimePoint.T60M), ("m2", TimePoint.T3H)}


def test_replay_bets_have_their_own_bankroll(tmp_path):
    store = _store(tmp_path)
    [account] = store.accounts()
    store.place(replace(_bet(account.id, stake=300), replay=True))
    assert store.free_bankroll(account.id) == 10_000
    assert store.free_bankroll(account.id, replay=True) == 9_700
