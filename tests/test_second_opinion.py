import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from predict.find import Match, Team
from predict.http import CachedHttp
from predict.names import Aliases
from predict.schema import SecondOpinion
from predict.second_opinion import BASE_URL, second_opinion

FIXTURES = Path(__file__).parent / "fixtures" / "api_football"
FIXTURES_BODY = (FIXTURES / "fixtures-2026-12-09.json").read_text()
PREDICTIONS_BODY = (FIXTURES / "predictions-1635610.json").read_text()
KEY = "test-key"
NOW = datetime(2026, 12, 9, 15, 0, tzinfo=UTC)

ARSENAL_REAL = Match(
    competition="CL",
    home=Team(id=57, name="Arsenal FC", short_name="Arsenal", tla="ARS"),
    away=Team(id=86, name="Real Madrid CF", short_name="Real Madrid", tla="RMA"),
    kickoff=datetime(2026, 12, 9, 20, 0, tzinfo=UTC),
    status="scheduled",
    stage="LEAGUE_STAGE",
    football_data_org_id=555,
)


def predictions_with(**changes) -> str:
    data = json.loads(PREDICTIONS_BODY)
    data["response"][0]["predictions"].update(changes)
    return json.dumps(data)


def error_body(get: str, errors: dict) -> str:
    return json.dumps({"get": get, "parameters": {}, "errors": errors, "results": 0, "response": []})


class Api:
    """Serves the recorded API-Football responses through a MockTransport; tests swap bodies per endpoint."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.now = NOW
        self.requests: list[httpx.Request] = []
        self.bodies = {"fixtures": FIXTURES_BODY, "predictions": PREDICTIONS_BODY}
        self.status = 200

    def http(self, *, fresh: bool = False) -> CachedHttp:
        client = httpx.Client(transport=httpx.MockTransport(self._handle))
        return CachedHttp(client, db_path=self.db_path, now=lambda: self.now, sleep=lambda s: None, fresh=fresh)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        endpoint = request.url.path.rsplit("/", 1)[-1]
        return httpx.Response(self.status, text=self.bodies[endpoint])

    def paths(self) -> list[str]:
        return [r.url.path.rsplit("/", 1)[-1] for r in self.requests]

    def run(self, match: Match = ARSENAL_REAL, *, key: str = KEY, aliases: Aliases | None = None, fresh=False):
        return second_opinion(match, self.now, http=self.http(fresh=fresh), api_key=key, aliases=aliases or Aliases())


@pytest.fixture
def api(tmp_path):
    return Api(tmp_path / "cache" / "http.db")


def assert_skipped(result, fragment: str) -> None:
    assert result.opinion == SecondOpinion(source="api_football", status="skipped", markets=[], advice=None, raw=None)
    assert len(result.warnings) == 1
    assert result.warnings[0].source == "second_opinion"
    assert fragment in result.warnings[0].message.lower()


# --- the happy path, on recorded responses ---


def test_ok_on_matchday(api):
    result = api.run()

    assert result.api_football_id == 1635610
    assert result.warnings == ()
    opinion = result.opinion
    assert opinion.status == "ok"
    assert opinion.source == "api_football"
    [match_result, over_15, over_25] = [m.model_dump() for m in opinion.markets]
    assert match_result == {"market": "match_result", "probabilities": {"home": 0.45, "draw": 0.45, "away": 0.1}}
    assert over_15 == {"market": "total_goals", "line": 1.5, "probabilities": None, "pick": "over"}
    assert over_25 == {"market": "total_goals", "line": 2.5, "probabilities": None, "pick": None}
    assert opinion.advice == "Combo Double chance : Arsenal or draw and +1.5 goals"
    assert opinion.raw == json.loads(PREDICTIONS_BODY)["response"][0]["predictions"]


def test_requests_use_base_url_key_header_and_kickoff_date(api):
    api.run()

    fixtures, predictions = api.requests
    assert str(fixtures.url) == f"{BASE_URL}fixtures?date=2026-12-09"
    assert str(predictions.url) == f"{BASE_URL}predictions?fixture=1635610"
    assert all(r.headers["x-apisports-key"] == KEY for r in api.requests)


def test_senior_match_not_confused_with_same_day_youth_match(api):
    # The recorded day also has "Arsenal U19 v Real Madrid U19" (UEFA Youth League).
    assert api.run().api_football_id == 1635610


def test_short_name_helps_match(api):
    inter = Match(
        competition="CL",
        home=Team(id=4, name="Borussia Dortmund", short_name="Dortmund"),
        away=Team(id=108, name="FC Internazionale Milano", short_name="Inter"),
        kickoff=datetime(2026, 12, 9, 20, 0, tzinfo=UTC),
        status="scheduled",
    )
    assert api.run(inter).api_football_id == 1635650


def test_api_football_alias_override(api):
    weird = Match(
        competition="CL",
        home=Team(id=1, name="Gunners United", short_name="Gunners"),
        away=Team(id=86, name="Real Madrid CF", short_name="Real Madrid"),
        kickoff=datetime(2026, 12, 9, 20, 0, tzinfo=UTC),
        status="scheduled",
    )
    assert_skipped(api.run(weird), "no confident")
    aliases = Aliases(source={"api_football": {"arsenal": "Gunners United"}})
    assert api.run(weird, aliases=aliases).api_football_id == 1635610


# --- caches ---


def test_fixture_id_cached_forever_and_not_bypassed_by_fresh(api):
    api.run()
    api.now = NOW + timedelta(days=1)  # still inside the Free window (today-2 .. today)
    result = api.run(fresh=True)
    assert result.opinion.status == "ok"
    assert api.paths() == ["fixtures", "predictions", "predictions"]


def test_second_opinion_cached_6h_and_bypassed_by_fresh(api):
    api.run()
    api.now = NOW + timedelta(hours=5, minutes=59)
    api.run()
    assert api.paths() == ["fixtures", "predictions"]
    api.run(fresh=True)
    assert api.paths() == ["fixtures", "predictions", "predictions"]
    api.now = NOW + timedelta(hours=12, minutes=1)
    api.run()
    assert api.paths() == ["fixtures", "predictions", "predictions", "predictions"]


# --- Total Goals mapping ---


@pytest.mark.parametrize(
    ("under_over", "pick_15", "pick_25"),
    [
        ("+1.5", "over", None),
        ("-1.5", "under", "under"),
        ("+2.5", "over", "over"),
        ("-2.5", None, "under"),
        ("+3.5", "over", "over"),
        ("-3.5", None, None),
        ("+0.5", None, None),
        ("-4.5", None, None),
        ("Over 2.5", "over", "over"),
        ("Under 1.5", "under", "under"),
        ("under 2.5", None, "under"),
        ("Over 0.5", None, None),
        (None, None, None),
        ("", None, None),
        ("garbage", None, None),
    ],
)
def test_total_goals_pick_only_where_under_over_names_or_implies_the_line(api, under_over, pick_15, pick_25):
    api.bodies["predictions"] = predictions_with(under_over=under_over)
    result = api.run()
    assert result.opinion.status == "ok"
    lines = {m.line: m.pick for m in result.opinion.markets if m.market == "total_goals"}
    assert lines == {1.5: pick_15, 2.5: pick_25}
    assert all(m.probabilities is None for m in result.opinion.markets if m.market == "total_goals")


# --- failures: skipped + warning, never raises ---


def test_missing_key_skips_without_calling(api):
    assert_skipped(api.run(key=""), "key")
    assert api.requests == []


def test_before_matchday_skips_without_calling(api):
    api.now = datetime(2026, 12, 8, 23, 0, tzinfo=UTC)
    result = api.run()
    assert_skipped(result, "matchday")
    assert result.api_football_id is None
    assert api.requests == []


def test_beyond_free_window_skips_without_calling(api):
    api.now = NOW + timedelta(days=3)
    assert_skipped(api.run(), "matchday")
    assert api.requests == []


def test_no_confident_match_skips(api):
    nowhere = Match(
        competition="PL",
        home=Team(id=1, name="Nowhere Rovers FC", short_name="Nowhere"),
        away=Team(id=2, name="Elsewhere Town FC", short_name="Elsewhere"),
        kickoff=datetime(2026, 12, 9, 20, 0, tzinfo=UTC),
        status="scheduled",
    )
    result = api.run(nowhere)
    assert_skipped(result, "no confident")
    assert result.api_football_id is None
    assert api.paths() == ["fixtures"]


def test_out_of_credits_on_http_200_skips_and_is_not_cached(api):
    api.bodies["predictions"] = error_body(
        "predictions", {"requests": "You have reached the request limit for the day, Go to your dashboard."}
    )
    result = api.run()
    assert_skipped(result, "request limit")
    assert result.api_football_id == 1635610

    api.bodies["predictions"] = PREDICTIONS_BODY
    assert api.run().opinion.status == "ok"


def test_fixtures_error_on_http_200_skips_and_is_not_cached_forever(api):
    api.bodies["fixtures"] = error_body("fixtures", {"plan": "Free plans do not have access to this date."})
    assert_skipped(api.run(), "free plans")

    api.bodies["fixtures"] = FIXTURES_BODY
    assert api.run().opinion.status == "ok"
    assert api.paths() == ["fixtures", "fixtures", "predictions"]


def test_errors_as_a_list_also_detected(api):
    api.bodies["predictions"] = json.dumps({"errors": ["token invalid"], "results": 0, "response": []})
    assert_skipped(api.run(), "token invalid")


def test_http_error_skips(api):
    api.status = 500
    assert_skipped(api.run(), "http 500")


def test_network_error_skips(api, tmp_path):
    def down(request):
        raise httpx.ConnectError("no route", request=request)

    http = CachedHttp(httpx.Client(transport=httpx.MockTransport(down)), db_path=tmp_path / "x.db", now=lambda: NOW)
    assert_skipped(second_opinion(ARSENAL_REAL, NOW, http=http, api_key=KEY, aliases=Aliases()), "no route")


def test_empty_predictions_response_skips(api):
    api.bodies["predictions"] = json.dumps({"errors": [], "results": 0, "response": []})
    assert_skipped(api.run(), "no prediction")


def test_malformed_percent_skips(api):
    api.bodies["predictions"] = predictions_with(percent={"home": "lots", "draw": None, "away": "10%"})
    assert_skipped(api.run(), "unexpected")
