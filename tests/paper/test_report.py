from datetime import UTC, datetime, timedelta

from predict.paper.report import account_report
from predict.paper.store import Bet, PaperStore
from predict.paper.strategy import HEADLINE, TimePoint

T0 = datetime(2026, 12, 12, 14, 0, tzinfo=UTC)


def _place(store, account_id, n, *, stake, price, status, payout, closing, age_s):
    bet_id = store.place(
        Bet(
            account_id=account_id,
            match_key=f"m{n}",
            fixture_id=n,
            time_point=TimePoint.T60M,
            market="match_result",
            answer="home",
            price=price,
            bookmaker="1xBet",
            price_age_s=age_s,
            prob=0.5,
            edge=0.1,
            stake=stake,
            placed_at=T0 + timedelta(hours=n),
        )
    )
    if status != "open":
        store.settle(
            bet_id, status, payout=payout, settled_at=T0 + timedelta(hours=n, minutes=110), closing_price=closing
        )


def test_account_report_totals_roi_drawdown_clv_and_price_age(tmp_path):
    store = PaperStore(tmp_path / "paper.db")
    store.seed([HEADLINE[1]], now=T0)
    [acc] = store.accounts()
    _place(store, acc.id, 1, stake=200, price=2.0, status="won", payout=400, closing=1.8, age_s=1800)  # +200
    _place(store, acc.id, 2, stake=200, price=2.0, status="lost", payout=0, closing=2.2, age_s=5400)  # −200
    _place(store, acc.id, 3, stake=200, price=2.0, status="lost", payout=0, closing=2.0, age_s=5400)  # −200
    _place(store, acc.id, 4, stake=100, price=3.0, status="void", payout=100, closing=None, age_s=12000)
    _place(store, acc.id, 5, stake=100, price=2.0, status="open", payout=None, closing=None, age_s=60)
    r = account_report(store, acc)
    assert (r.bets, r.settled, r.won, r.lost, r.void) == (5, 4, 1, 2, 1)
    assert r.staked == 600 and r.profit == -200  # void and open Stakes are not staked
    assert round(r.roi, 4) == -0.3333
    assert r.bankroll == 9_800
    assert r.max_drawdown == 400  # peak 10,200 after bet 1, trough 9,800
    # CLV = price / closing − 1: 2.0/1.8 − 1 = 0.1111, 2.0/2.2 − 1 = −0.0909, 2.0/2.0 − 1 = 0
    assert round(r.mean_clv, 4) == 0.0067
    assert r.roi_by_price_age == {"<60m": 1.0, "60-180m": -1.0, ">180m": None}
    assert r.headline == "H2" and r.passes is False
