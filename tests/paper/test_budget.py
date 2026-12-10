"""The daily API-Football budget keeps headroom for higher priorities."""

from datetime import UTC, datetime
from pathlib import Path

import httpx

from predict.find import Match, Team
from predict.http import CachedHttp
from predict.names import Aliases
from predict.paper.budget import Budget
from predict.second_opinion import second_opinion

NOW = datetime(2026, 12, 10, 18, 0, tzinfo=UTC)
_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "api_football"
_MATCHDAY = datetime(2026, 12, 9, 15, 0, tzinfo=UTC)
_ARSENAL_REAL = Match(
    competition="CL",
    home=Team(id=57, name="Arsenal FC", short_name="Arsenal", tla="ARS"),
    away=Team(id=86, name="Real Madrid CF", short_name="Real Madrid", tla="RMA"),
    kickoff=datetime(2026, 12, 9, 20, 0, tzinfo=UTC),
    status="scheduled",
    stage="LEAGUE_STAGE",
    football_data_org_id=555,
)


def test_t24_refused_when_only_reserved_headroom_remains_but_live_is_allowed(tmp_path):
    # Free plan is 100 calls. Reserves held for the rest of the UTC day: live 30, t60 40, results 6.
    # 23 calls spent leaves 77, so one t24 call still leaves the 76 reserved. The next t24 call does not.
    budget = Budget(tmp_path / "paper.db", now=lambda: NOW)
    assert budget.try_spend("live", "odds/live", calls=23)
    assert budget.try_spend("t24", "odds") is True
    assert budget.try_spend("t24", "fixtures") is False
    assert budget.used(NOW.date()) == 24
    assert budget.try_spend("live", "odds/live") is True
    assert budget.used(NOW.date()) == 25


def test_t60_stops_at_the_live_reserve(tmp_path):
    # 70 spent leaves exactly the 30-call live reserve. t60 may not take it; live may.
    budget = Budget(tmp_path / "paper.db", now=lambda: NOW)
    assert budget.try_spend("live", "fixtures", calls=70)
    assert budget.try_spend("t60", "predictions") is False
    assert budget.try_spend("live", "odds/live") is True
    assert budget.used(NOW.date()) == 71


def test_used_resets_when_the_utc_day_rolls(tmp_path):
    clock = [NOW]
    budget = Budget(tmp_path / "paper.db", now=lambda: clock[0])
    assert budget.try_spend("t24", "odds") is True
    clock[0] = datetime(2026, 12, 11, 0, 5, tzinfo=UTC)
    assert budget.used(NOW.date()) == 1
    assert budget.used(clock[0].date()) == 0
    assert budget.try_spend("t24", "odds") is True
    assert budget.used(clock[0].date()) == 1


def test_requests_error_uses_up_the_day(tmp_path):
    budget = Budget(tmp_path / "paper.db", now=lambda: NOW)
    assert budget.try_spend("t60", "predictions") is True
    budget.note_requests_error()
    assert budget.used(NOW.date()) == 100
    assert budget.try_spend("live", "odds/live") is False


class _OpinionFeed:
    def __init__(self, db_path: Path) -> None:
        self.requests: list[httpx.Request] = []
        self.bodies = {
            "fixtures": (_FIXTURES / "fixtures-2026-12-09.json").read_text(),
            "predictions": (_FIXTURES / "predictions-1635610.json").read_text(),
        }
        self.db_path = db_path

    def http(self) -> CachedHttp:
        client = httpx.Client(transport=httpx.MockTransport(self._handle))
        return CachedHttp(client, db_path=self.db_path, now=lambda: _MATCHDAY, sleep=lambda _s: None)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(200, text=self.bodies[request.url.path.rsplit("/", 1)[-1]])


def test_second_opinion_charges_t60_and_a_missing_budget_is_a_no_op(tmp_path):
    plain = _OpinionFeed(tmp_path / "plain.db")
    plain_result = second_opinion(_ARSENAL_REAL, _MATCHDAY, http=plain.http(), api_key="test-key", aliases=Aliases())
    assert plain_result.opinion.status == "ok"

    feed = _OpinionFeed(tmp_path / "http.db")
    http = feed.http()
    budget = Budget(tmp_path / "paper.db", now=lambda: _MATCHDAY)
    # 24 calls already spent leaves exactly the 76 held for live, t60 and results. t24 could not take
    # another call; t60 still can. Both of Second Opinion's calls have to land on t60.
    assert budget.try_spend("live", "odds/live", calls=24)
    charged = second_opinion(_ARSENAL_REAL, _MATCHDAY, http=http, api_key="test-key", aliases=Aliases(), budget=budget)
    assert charged.opinion.status == "ok"
    assert charged.api_football_id == 1635610
    assert budget.used(_MATCHDAY.date()) == 26

    # Fixtures are cached forever and the opinion for 6h, so a repeat spends nothing.
    again = second_opinion(_ARSENAL_REAL, _MATCHDAY, http=http, api_key="test-key", aliases=Aliases(), budget=budget)
    assert again.opinion.status == "ok"
    assert budget.used(_MATCHDAY.date()) == 26
    assert len(feed.requests) == 2


def test_second_opinion_skips_without_calling_when_t60_cannot_spend(tmp_path):
    feed = _OpinionFeed(tmp_path / "http.db")
    budget = Budget(tmp_path / "paper.db", now=lambda: _MATCHDAY, limit=30)  # the whole day is the live reserve
    result = second_opinion(
        _ARSENAL_REAL, _MATCHDAY, http=feed.http(), api_key="test-key", aliases=Aliases(), budget=budget
    )
    assert result.opinion.status == "skipped"
    assert "budget" in result.warnings[0].message.lower()
    assert budget.used(_MATCHDAY.date()) == 0
    assert feed.requests == []


def test_second_opinion_requests_error_uses_up_the_day(tmp_path):
    feed = _OpinionFeed(tmp_path / "http.db")
    feed.bodies["predictions"] = (
        '{"get":"predictions","parameters":{},"errors":{"requests":"You have reached the request limit for the day"},'
        '"results":0,"response":[]}'
    )
    budget = Budget(tmp_path / "paper.db", now=lambda: _MATCHDAY)
    result = second_opinion(
        _ARSENAL_REAL, _MATCHDAY, http=feed.http(), api_key="test-key", aliases=Aliases(), budget=budget
    )
    assert result.opinion.status == "skipped"
    assert budget.used(_MATCHDAY.date()) == 100
    assert budget.try_spend("live", "odds/live") is False
