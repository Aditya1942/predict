from datetime import UTC, datetime

from fastapi.testclient import TestClient

from predict.history import History
from predict.paper.store import Bet, PaperStore
from predict.paper.strategy import HEADLINE, TimePoint
from predict.upcoming import UpcomingStore
from predict.web.app import Services, create_app

T0 = datetime(2026, 12, 12, 14, 0, tzinfo=UTC)


def _client(tmp_path) -> tuple[TestClient, PaperStore]:
    store = PaperStore(tmp_path / "paper.db")
    store.seed(HEADLINE[:3], now=T0)
    services = Services(
        history=History(tmp_path / "h.db"),
        upcoming=UpcomingStore(tmp_path / "u.db"),
        steps=lambda fresh: None,
        sync=lambda: [],
        rho=lambda code: None,
        paper=store,
    )
    return TestClient(create_app(services, dist=None)), store


def test_leaderboard_sorts_and_filters(tmp_path):
    client, store = _client(tmp_path)
    h2 = next(a for a in store.accounts() if a.headline == "H2")
    bet_id = store.place(
        Bet(
            account_id=h2.id,
            match_key="m",
            fixture_id=1,
            time_point=TimePoint.T60M,
            market="match_result",
            answer="home",
            price=2.0,
            bookmaker="1xBet",
            price_age_s=60,
            prob=0.6,
            edge=0.2,
            stake=200,
            placed_at=T0,
        )
    )
    store.settle(bet_id, "won", payout=400, settled_at=T0, closing_price=1.9)
    body = client.get("/api/paper/accounts", params={"headline": True, "sort": "profit"}).json()
    assert body["total"] == 3
    assert [i["headline"] for i in body["items"]][0] == "H2"
    assert body["items"][0]["profit"] == 200 and body["items"][0]["strategy"]["time_point"] == "T60M"
    totals = client.get("/api/paper/accounts", params={"market": "total_goals_1_5"}).json()
    assert sorted(i["headline"] for i in totals["items"]) == ["H1", "H2"]  # H3 is Match Result only


def test_account_has_curve_and_bets_and_404(tmp_path):
    client, store = _client(tmp_path)
    account = store.accounts()[0]
    body = client.get(f"/api/paper/accounts/{account.id}").json()
    assert body["curve"] == [{"at": T0.isoformat(), "bankroll": 10_000}] and body["paper_bets"] == [] and body["bets"] == 0
    assert client.get("/api/paper/accounts/999").status_code == 404


def test_missed_counts_by_day(tmp_path):
    client, store = _client(tmp_path)
    store.missed("m", TimePoint.T24H, "quota", at=datetime.now(UTC))
    body = client.get("/api/paper/missed").json()
    assert list(body.values()) == [{"quota": 1}]
