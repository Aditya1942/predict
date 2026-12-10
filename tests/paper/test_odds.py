"""API-Football prices, live state and results, over recorded bodies. No network."""

import json
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pytest

from predict.http import CachedHttp, SourceError
from predict.names import Aliases
from predict.paper.budget import Budget
from predict.paper.odds import ApiFootball, FinalScore, LiveState, Snapshot
from predict.paper.strategy import MATCH_RESULT, TOTAL_1_5, TOTAL_2_5

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "api_football"
NOW = datetime(2026, 12, 10, 16, 0, tzinfo=UTC)
KEY = "test-key"


def _prices(home, draw, away, over15, under15, over25, under25):
    return {
        (MATCH_RESULT, "home"): home,
        (MATCH_RESULT, "draw"): draw,
        (MATCH_RESULT, "away"): away,
        (TOTAL_1_5, "over"): over15,
        (TOTAL_1_5, "under"): under15,
        (TOTAL_2_5, "over"): over25,
        (TOTAL_2_5, "under"): under25,
    }


class Feed:
    def __init__(self, db_path: Path) -> None:
        self.requests: list[httpx.Request] = []
        self.bodies = {
            "odds": (FIXTURES / "odds-1636271.json").read_text(),
            "odds/live": (FIXTURES / "odds-live.json").read_text(),
            "fixtures-live": (FIXTURES / "fixtures-live.json").read_text(),
            "fixtures-2026-12-10": (FIXTURES / "fixtures-2026-12-10.json").read_text(),
            "fixtures-2026-12-09": (FIXTURES / "fixtures-2026-12-09.json").read_text(),
        }
        self.db_path = db_path

    def http(self) -> CachedHttp:
        client = httpx.Client(transport=httpx.MockTransport(self._handle))
        return CachedHttp(client, db_path=self.db_path, now=lambda: NOW, sleep=lambda _s: None)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path.removeprefix("/")
        if path == "fixtures":
            day = request.url.params.get("date")
            path = "fixtures-live" if request.url.params.get("live") == "all" else f"fixtures-{day}"
        return httpx.Response(200, text=self.bodies[path])


def test_prematch_snapshot_keeps_each_bookmakers_prices_and_the_feed_update_time(tmp_path):
    feed = Feed(tmp_path / "http.db")
    budget = Budget(tmp_path / "paper.db", now=lambda: NOW)
    api = ApiFootball(feed.http(), KEY, Aliases(), budget, lambda: NOW)

    snapshot = api.prematch(1636271, "t60")

    assert snapshot == Snapshot(
        fixture_id=1636271,
        fetched_at=NOW,
        updated_at=datetime(2026, 12, 10, 12, 10, 20, tzinfo=UTC),
        prices={
            4: _prices(4.69, 4.12, 1.73, 1.22, 4.37, 1.72, 2.19),
            8: _prices(4.75, 3.90, 1.70, 1.20, 4.50, 1.67, 2.20),
            11: _prices(4.81, 4.14, 1.75, 1.20, 4.39, 1.73, 2.26),
        },
    )
    assert budget.used(NOW.date()) == 1
    assert [r.headers["x-apisports-key"] for r in feed.requests] == [KEY]
    again = api.prematch(1636271, "t60")
    assert again == snapshot
    assert budget.used(NOW.date()) == 1
    assert len(feed.requests) == 1


def test_unmapped_fixture_is_absent_and_a_clear_pair_is_kept(tmp_path):
    feed = Feed(tmp_path / "http.db")
    budget = Budget(tmp_path / "paper.db", now=lambda: NOW)
    api = ApiFootball(feed.http(), KEY, Aliases(), budget, lambda: NOW)
    senior = datetime(2026, 12, 9, 20, 0, tzinfo=UTC)
    youth = datetime(2026, 12, 9, 13, 0, tzinfo=UTC)
    missing = ("No Such Club", "Other Athletic", senior)

    ids = api.fixture_ids(
        date(2026, 12, 9),
        [
            ("Arsenal FC", "Real Madrid CF", senior),
            ("Arsenal U19", "Real Madrid U19", youth),
            missing,
        ],
        "results",
    )

    assert ids[("Arsenal FC", "Real Madrid CF", senior)] == 1635610
    assert ids[("Arsenal U19", "Real Madrid U19", youth)] == 1637406
    assert missing not in ids
    assert budget.used(NOW.date()) == 1


def test_live_joins_prices_with_the_score_and_marks_a_red_card(tmp_path):
    feed = Feed(tmp_path / "http.db")
    budget = Budget(tmp_path / "paper.db", now=lambda: NOW)
    api = ApiFootball(feed.http(), KEY, Aliases(), budget, lambda: NOW)

    states = api.live()

    assert states is not None
    assert states[1621414] == LiveState(
        fixture_id=1621414,
        status="1H",
        minute=33,
        home_goals=2,
        away_goals=0,
        red_card=False,
        prices={
            (MATCH_RESULT, "home"): 1.002,
            (MATCH_RESULT, "draw"): 51.0,
            (MATCH_RESULT, "away"): 51.0,
            (TOTAL_2_5, "over"): 1.01,
            (TOTAL_2_5, "under"): 15.0,
        },
    )
    assert states[1606576] == LiveState(
        fixture_id=1606576,
        status="HT",
        minute=45,
        home_goals=0,
        away_goals=0,
        red_card=True,
        prices={},
    )
    # In the odds feed only: no events row, so no red card, and the long status is all we have.
    assert states[1655335] == LiveState(
        fixture_id=1655335,
        status="First Half",
        minute=30,
        home_goals=1,
        away_goals=0,
        red_card=False,
        prices=_prices(1.571, 3.75, 4.5, 1.083, 7.0, 1.444, 2.625),
    )
    assert budget.used(NOW.date()) == 2
    assert api.live() == states
    assert budget.used(NOW.date()) == 2
    assert len(feed.requests) == 2


def test_suspended_live_answer_is_none(tmp_path):
    feed = Feed(tmp_path / "http.db")
    body = json.loads(feed.bodies["odds/live"])
    draw = next(
        value
        for item in body["response"]
        if item["fixture"]["id"] == 1655335
        for market in item["odds"]
        if market["name"] == "Fulltime Result"
        for value in market["values"]
        if value["value"] == "Draw"
    )
    draw["suspended"] = True
    feed.bodies["odds/live"] = json.dumps(body)
    api = ApiFootball(feed.http(), KEY, Aliases(), Budget(tmp_path / "paper.db", now=lambda: NOW), lambda: NOW)

    prices = api.live()[1655335].prices

    assert prices[(MATCH_RESULT, "draw")] is None
    assert prices[(MATCH_RESULT, "home")] == 1.571


def test_results_settle_on_the_90_minute_score_and_share_the_fixtures_call(tmp_path):
    feed = Feed(tmp_path / "http.db")
    budget = Budget(tmp_path / "paper.db", now=lambda: NOW)
    api = ApiFootball(feed.http(), KEY, Aliases(), budget, lambda: NOW)
    day = date(2026, 12, 10)

    assert api.fixture_ids(day, [], "results") == {}
    scores = api.results(day)

    assert scores[1653979] == FinalScore(1653979, "FT", 2, 2)
    assert scores[1651876] == FinalScore(1651876, "PEN", 0, 0)  # penalties were 0-2; the 90 minutes were 0-0
    assert scores[1636271] == FinalScore(1636271, "NS", None, None)
    assert budget.used(NOW.date()) == 1
    assert len(feed.requests) == 1


def test_plan_error_raises_source_error(tmp_path):
    feed = Feed(tmp_path / "http.db")
    feed.bodies["odds"] = json.dumps(
        {
            "get": "odds",
            "parameters": {"season": "2026"},
            "errors": {"plan": "Free plans do not have access to this season, try from 2022 to 2024."},
            "results": 0,
            "response": [],
        }
    )
    budget = Budget(tmp_path / "paper.db", now=lambda: NOW)
    api = ApiFootball(feed.http(), KEY, Aliases(), budget, lambda: NOW)

    with pytest.raises(SourceError, match="plan"):
        api.prematch(1636271, "t60")

    assert budget.used(NOW.date()) == 1


def test_requests_error_uses_up_the_rest_of_the_day(tmp_path):
    feed = Feed(tmp_path / "http.db")
    feed.bodies["odds"] = json.dumps(
        {
            "get": "odds",
            "parameters": {},
            "errors": {"requests": "You have reached the request limit for the day"},
            "results": 0,
            "response": [],
        }
    )
    budget = Budget(tmp_path / "paper.db", now=lambda: NOW)
    api = ApiFootball(feed.http(), KEY, Aliases(), budget, lambda: NOW)

    with pytest.raises(SourceError, match="requests"):
        api.prematch(1636271, "t60")

    assert budget.used(NOW.date()) == 100
    assert api.live() is None
    assert [r.url.path for r in feed.requests] == ["/odds"]


def test_t24_prematch_refused_when_only_reserved_headroom_remains_but_live_is_allowed(tmp_path):
    feed = Feed(tmp_path / "http.db")
    budget = Budget(tmp_path / "paper.db", now=lambda: NOW)
    assert budget.try_spend("live", "odds/live", calls=24)  # 76 left: the live + t60 + results reserves
    api = ApiFootball(feed.http(), KEY, Aliases(), budget, lambda: NOW)

    assert api.prematch(1636271, "t24") is None
    assert feed.requests == []

    snapshot = api.prematch(1636271, "live")
    assert snapshot is not None
    assert snapshot.prices[11][(MATCH_RESULT, "away")] == 1.75
    assert len(feed.requests) == 1
