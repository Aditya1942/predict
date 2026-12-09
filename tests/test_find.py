"""find: user text -> one Match, over recorded football-data.org responses (tests/fixtures/football_data_org/).

The recorded world (fetched 2026-12-09 ~09:00 UTC): Arsenal FC (57) plays Real Madrid CF at home in the Champions
League on 2026-12-09 20:00 UTC (match 575280), then AFC Bournemouth (12-13) and Manchester United FC (12-20) in the PL.
"""

import copy
import json
import re
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from predict.claude import ClaudeFailed, ClaudeResult, FakeClaude
from predict.errors import Stop
from predict.find import (
    COMPETITIONS,
    AmbiguousTeam,
    FinishedMatch,
    FixtureSourceDown,
    MatchNotFound,
    NoMatchOnDate,
    Team,
    UnmappedTeam,
    competition_teams,
    find_match,
    resolve_team,
)
from predict.http import CachedHttp
from predict.names import Aliases
from predict.schema import Warning

ASSETS = Path(__file__).parent / "fixtures" / "football_data_org"
TOKEN = "test-token"
NOW = datetime(2026, 12, 9, 9, 0, tzinfo=UTC)
KICKOFF = datetime(2026, 12, 9, 20, 0, tzinfo=UTC)
ARSENAL = Team(57, "Arsenal FC", "Arsenal", "ARS")
REAL_MADRID = Team(86, "Real Madrid CF", "Real Madrid", "RMA")
WEB_WARNING = Warning(source="find", message="Match found via web, not football-data.org")


def _load(name: str):
    return json.loads((ASSETS / name).read_text(encoding="utf-8"))


class Clock:
    def __init__(self, t: datetime) -> None:
        self.t = t

    def __call__(self) -> datetime:
        return self.t


class FootballDataOrg:
    """A fake api.football-data.org serving the recorded responses. `pool` holds every known match (mutate it to
    make one live or finished); `down` fails every request, `fail` fails paths matching a regex with HTTP 500."""

    def __init__(self) -> None:
        self.pool: dict[int, dict] = {m["id"]: m for m in _load("team_57_matches.json")["matches"]}
        self.pool[575280] = _load("match_575280.json")
        self.requests: list[httpx.Request] = []
        self.down = False
        self.fail: str | None = None

    def match(self, match_id: int) -> dict:
        return self.pool[match_id]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if self.down:
            raise httpx.ConnectError("no route", request=request)
        if self.fail and re.search(self.fail, path):
            return httpx.Response(500, json={"message": "boom"})
        assert request.headers["X-Auth-Token"] == TOKEN
        if m := re.fullmatch(r"/v4/competitions/(\w+)/teams", path):
            return httpx.Response(200, json=_load(f"teams_{m[1]}.json"))
        if m := re.fullmatch(r"/v4/teams/(\d+)/matches", path):
            team_id, params = int(m[1]), request.url.params
            day_from, day_to = date.fromisoformat(params["dateFrom"]), date.fromisoformat(params["dateTo"])
            matches = [
                copy.deepcopy(x)
                for x in self.pool.values()
                if team_id in (x["homeTeam"]["id"], x["awayTeam"]["id"])
                and day_from <= date.fromisoformat(x["utcDate"][:10]) <= day_to
            ]
            return httpx.Response(200, json={"filters": dict(params), "resultSet": {}, "matches": matches})
        if m := re.fullmatch(r"/v4/matches/(\d+)", path):
            found = self.pool.get(int(m[1]))
            return httpx.Response(200, json=found) if found else httpx.Response(404, json={"message": "not found"})
        return httpx.Response(404, json={"message": f"no route {path}"})

    def paths(self) -> list[str]:
        return [r.url.path.removeprefix("/v4") for r in self.requests]


class World:
    def __init__(self, tmp_path: Path) -> None:
        self.api = FootballDataOrg()
        self.clock = Clock(NOW)
        self.db = tmp_path / "cache" / "http.db"
        self.sleeps: list[float] = []
        self.http = self.reopen()
        self.claude = FakeClaude()
        self.aliases = Aliases.load()

    def reopen(self, *, fresh: bool = False) -> CachedHttp:
        client = httpx.Client(transport=httpx.MockTransport(self.api))
        return CachedHttp(client, db_path=self.db, now=self.clock, sleep=self.sleeps.append, fresh=fresh)

    def find(self, text: str, when: datetime | None = None, day: date | None = None, **kw):
        if when is not None:
            self.clock.t = when
        return find_match(
            text,
            self.clock.t,
            day,
            http=kw.pop("http", self.http),
            claude=self.claude,
            token=TOKEN,
            aliases=self.aliases,
            **kw,
        )

    def resolve(self, text: str, **kw) -> Team:
        return resolve_team(text, http=self.http, token=TOKEN, aliases=self.aliases, **kw)


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


def _set_live(match: dict, status: str, score: tuple[int, int] | None, minute: int | None = None) -> None:
    match["status"] = status
    if score is not None:
        match["score"]["fullTime"] = {"home": score[0], "away": score[1]}
    if minute is not None:
        match["minute"] = minute


# --- the happy path ---


def test_finds_the_next_match_between_two_teams(w):
    match = w.find("Arsenal v Real Madrid")
    assert match.competition == "CL"
    assert match.home == ARSENAL
    assert match.away == REAL_MADRID
    assert match.kickoff == KICKOFF
    assert match.status == "scheduled"
    assert (match.score, match.minute) == (None, None)
    assert match.stage == "LEAGUE_STAGE"
    assert not match.neutral
    assert match.football_data_org_id == 575280
    assert match.warnings == ()


@pytest.mark.parametrize(
    "text",
    [
        "arsenal vs real madrid",
        "Arsenal v. Real Madrid",
        "Arsenal - Real Madrid",
        "Arsenal – Real Madrid",
        "Arsenal — Real Madrid",
        "Real Madrid v Arsenal",  # order does not matter: Arsenal are at home
        "ARS v RMA",  # exact TLA
    ],
)
def test_query_forms(w, text):
    match = w.find(text)
    assert (match.home.name, match.away.name) == ("Arsenal FC", "Real Madrid CF")


def test_single_team_gives_its_next_match(w):
    assert w.find("arsenal").football_data_org_id == 575280
    bournemouth = w.find("Bournemouth")
    assert (bournemouth.home.name, bournemouth.away.name) == ("Arsenal FC", "AFC Bournemouth")


def test_user_alias(w):
    match = w.find("arsenal v man utd")
    assert match.away == Team(66, "Manchester United FC", "Man United", "MUN")
    assert match.competition == "PL"


def test_requests_use_the_token_and_the_six_competitions(w):
    w.find("Arsenal v Real Madrid")
    teams = [r for r in w.api.requests if r.url.path.endswith("/teams")]
    assert sorted(r.url.path.split("/")[3] for r in teams) == sorted(COMPETITIONS)
    (fixtures,) = [r for r in w.api.requests if r.url.path == "/v4/teams/57/matches"]
    assert set(fixtures.url.params["competitions"].split(",")) == set(COMPETITIONS)
    assert fixtures.url.params["dateTo"] == "2026-12-23"


def test_throttles_to_the_free_tier_rate(w):
    w.find("Arsenal v Real Madrid")
    assert w.sleeps and all(s <= 6.5 for s in w.sleeps)


# --- the look-ahead window and --date ---


def test_match_beyond_14_days_is_not_found(w):
    with pytest.raises(MatchNotFound):  # Arsenal v Man United kicks off 2026-12-20 16:30, > 14 days after 12-05
        w.find("Arsenal v Man Utd", when=datetime(2026, 12, 5, 12, 0, tzinfo=UTC))


def test_no_match_between_two_teams(w):
    with pytest.raises(MatchNotFound, match="Chelsea"):
        w.find("Arsenal v Chelsea")


def test_date_picks_the_match_on_that_day(w):
    assert w.find("Arsenal", day=date(2026, 12, 13)).away.name == "AFC Bournemouth"


def test_no_match_on_date(w):
    with pytest.raises(NoMatchOnDate):
        w.find("Arsenal", day=date(2026, 12, 14))


@pytest.mark.parametrize("day", [date(2026, 12, 8), date(2026, 12, 24)])
def test_date_outside_the_window(w, day):
    with pytest.raises(NoMatchOnDate, match="14 days"):
        w.find("Arsenal", day=day)


def test_postponed_matches_are_skipped(w):
    w.api.match(575280)["status"] = "POSTPONED"
    assert w.find("Arsenal").away.name == "AFC Bournemouth"


# --- team lookup ---


def test_ambiguous_alias_raises_without_a_chooser(w):
    with pytest.raises(AmbiguousTeam) as e:
        w.find("Arsenal v Real")
    assert {t.name for t in e.value.candidates} == {"Real Madrid CF", "Real Betis Balompié", "Real Sociedad de Fútbol"}
    assert isinstance(e.value, Stop)


def test_ambiguous_alias_asks_the_chooser(w):
    asked = []

    def choose(text, candidates):
        asked.append((text, [t.name for t in candidates]))
        return next(t for t in candidates if t.name == "Real Madrid CF")

    assert w.find("Arsenal v Real", choose=choose).away == REAL_MADRID
    assert asked == [("Real", ["Real Betis Balompié", "Real Madrid CF", "Real Sociedad de Fútbol"])]


def test_ambiguous_fuzzy_name(w):
    with pytest.raises(AmbiguousTeam) as e:
        w.find("Manchester")
    assert {t.name for t in e.value.candidates} >= {"Manchester City FC", "Manchester United FC"}


def test_duplicate_tla_is_ambiguous(w):
    with pytest.raises(AmbiguousTeam) as e:
        w.resolve("FCB")
    assert {t.name for t in e.value.candidates} >= {"FC Barcelona", "FC Bayern München"}


def test_unknown_team(w):
    with pytest.raises(MatchNotFound, match="Nowhere Rovers"):
        w.find("Nowhere Rovers")


def test_same_team_twice(w):
    with pytest.raises(MatchNotFound):
        w.find("Arsenal v ARS")


def test_resolve_team(w):
    assert w.resolve("spurs") == Team(73, "Tottenham Hotspur FC", "Tottenham", "TOT")
    assert w.resolve("Bayern").name == "FC Bayern München"
    assert w.resolve("atleti").name == "Club Atlético de Madrid"
    assert w.resolve("Strasbourg").tla == "RC"  # the recorded TLA is "RC " (trailing space)


def test_competition_teams(w):
    teams = competition_teams("PL", http=w.http, token=TOKEN)
    assert len(teams) == 20
    assert ARSENAL in teams


def test_competition_teams_unknown_code(w):
    with pytest.raises(ValueError):
        competition_teams("XX", http=w.http, token=TOKEN)


def test_competition_teams_down_with_cold_cache_stops(w):
    w.api.down = True
    with pytest.raises(FixtureSourceDown):
        competition_teams("PL", http=w.http, token=TOKEN)


# --- caching ---


def test_fixture_list_is_cached_for_an_hour(w):
    w.find("Arsenal")
    w.find("Arsenal", when=NOW + timedelta(minutes=59))
    assert w.api.paths().count("/teams/57/matches") == 1
    w.find("Arsenal", when=NOW + timedelta(minutes=61))
    assert w.api.paths().count("/teams/57/matches") == 2


def test_fresh_bypasses_the_fixture_list_but_not_team_lists(w):
    w.find("Arsenal")
    w.find("Arsenal", http=w.reopen(fresh=True))
    assert w.api.paths().count("/teams/57/matches") == 2
    assert w.api.paths().count("/competitions/PL/teams") == 1


def test_team_lists_are_cached_for_7_days(w):
    w.find("Arsenal")
    w.find("Arsenal", when=NOW + timedelta(days=6))
    assert w.api.paths().count("/competitions/PL/teams") == 1
    w.find("Arsenal", when=NOW + timedelta(days=7, minutes=1))
    assert w.api.paths().count("/competitions/PL/teams") == 2


def test_stale_team_lists_are_used_when_they_fail(w):
    w.find("Arsenal")
    w.api.fail = r"/teams$"
    assert w.find("Arsenal v Man Utd", when=NOW + timedelta(days=8)).football_data_org_id == 560699


# --- in play and finished ---


def test_in_play_score_and_minute_come_fresh(w):
    w.find("Arsenal", when=KICKOFF - timedelta(minutes=10))  # fixture list now cached with TIMED
    _set_live(w.api.match(575280), "IN_PLAY", (1, 0), minute=31)
    match = w.find("Arsenal", when=KICKOFF + timedelta(minutes=31))
    assert (match.status, match.score, match.minute) == ("in_play", (1, 0), 31)
    _set_live(w.api.match(575280), "IN_PLAY", (2, 0), minute=33)
    match = w.find("Arsenal", when=KICKOFF + timedelta(minutes=33))
    assert (match.score, match.minute) == ((2, 0), 33)
    assert w.api.paths().count("/teams/57/matches") == 1
    assert w.api.paths().count("/matches/575280") == 2
    assert match.warnings == ()


def test_half_time_without_a_minute_is_45(w):
    _set_live(w.api.match(575280), "PAUSED", (0, 1))
    match = w.find("Arsenal", when=KICKOFF + timedelta(minutes=50))
    assert (match.status, match.score, match.minute) == ("in_play", (0, 1), 45)
    assert w.claude.calls == []


def test_missing_minute_falls_back_to_claude_web(w):
    _set_live(w.api.match(575280), "IN_PLAY", (1, 1))
    w.claude.responses = [ClaudeResult("", {"minute": 67, "urls": ["https://www.bbc.co.uk/sport/football/live"]})]
    match = w.find("Arsenal", when=KICKOFF + timedelta(minutes=84))
    assert (match.status, match.score, match.minute) == ("in_play", (1, 1), 67)
    (call,) = w.claude.calls
    assert "WebSearch" in call["tools"]
    assert "Arsenal FC" in call["prompt"] and "Real Madrid CF" in call["prompt"]
    assert call["output_schema"] is not None
    assert [x.source for x in match.warnings] == ["find"]


def test_missing_minute_and_claude_fails_estimates_from_kickoff(w):
    _set_live(w.api.match(575280), "IN_PLAY", (1, 1))
    w.claude.responses = [ClaudeFailed("down")]
    match = w.find("Arsenal", when=KICKOFF + timedelta(minutes=20))
    assert match.minute == 20
    assert "estimated" in match.warnings[0].message
    w.claude.responses = [ClaudeFailed("down")]
    assert w.find("Arsenal", when=KICKOFF + timedelta(minutes=80)).minute == 65  # minus a 15-minute half-time


def test_kicked_off_but_still_timed_stays_scheduled(w):
    match = w.find("Arsenal", when=KICKOFF + timedelta(minutes=2))
    assert match.status == "scheduled"
    assert w.api.paths().count("/matches/575280") == 1  # checked fresh because kickoff has passed


def test_finished_match_is_refused(w):
    _set_live(w.api.match(575280), "FINISHED", (2, 1))
    with pytest.raises(FinishedMatch):
        w.find("Arsenal v Real Madrid", when=KICKOFF + timedelta(hours=2, minutes=30))
    with pytest.raises(FinishedMatch):
        w.find("Arsenal", day=date(2026, 12, 9))


def test_finished_match_found_fresh_after_a_cached_list(w):
    w.find("Arsenal v Real Madrid", when=KICKOFF + timedelta(minutes=80))
    _set_live(w.api.match(575280), "FINISHED", (2, 1))
    with pytest.raises(FinishedMatch):
        w.find("Arsenal v Real Madrid", when=KICKOFF + timedelta(minutes=115))


def test_single_team_skips_a_finished_match(w):
    _set_live(w.api.match(575280), "FINISHED", (2, 1))
    assert w.find("Arsenal", when=KICKOFF + timedelta(hours=2, minutes=30)).away.name == "AFC Bournemouth"


# --- Claude fixture fallback ---


def _web(**over) -> ClaudeResult:
    body = {
        "found": True,
        "competition": "CL",
        "home": "Arsenal",
        "away": "Real Madrid",
        "kickoff_utc": "2026-12-09T20:00:00Z",
        "status": "scheduled",
        "score_home": None,
        "score_away": None,
        "minute": None,
        "urls": ["https://www.uefa.com/uefachampionsleague/fixtures-results/"],
    }
    return ClaudeResult("", body | over)


def _warm_then_down(w, fail: str | None = None):
    """Cache the team lists (not the fixture list), then break football-data.org."""
    w.resolve("Arsenal")
    if fail is None:
        w.api.down = True
    else:
        w.api.fail = fail


@pytest.mark.parametrize("fail", [None, r"/matches$"])
def test_fallback_when_football_data_org_fails(w, fail):
    _warm_then_down(w, fail)
    w.claude.responses = [_web()]
    match = w.find("Arsenal v Real Madrid")
    assert (match.home, match.away) == (ARSENAL, REAL_MADRID)
    assert (match.competition, match.kickoff, match.status) == ("CL", KICKOFF, "scheduled")
    assert match.football_data_org_id is None
    assert match.warnings == (WEB_WARNING,)
    (call,) = w.claude.calls
    assert set(call["tools"]) == {"WebSearch", "WebFetch"}
    assert "Arsenal FC" in call["prompt"] and "Real Madrid CF" in call["prompt"]


def test_fallback_uses_stale_team_lists(w):
    _warm_then_down(w)
    w.claude.responses = [_web(home="Arsenal FC", away="Real Madrid CF", kickoff_utc="2027-01-01T20:00:00Z")]
    match = w.find("Arsenal v Real Madrid", when=datetime(2026, 12, 25, 12, 0, tzinfo=UTC))
    assert match.home.id == 57
    assert match.warnings == (WEB_WARNING,)


def test_fallback_in_play(w):
    _warm_then_down(w)
    w.claude.responses = [_web(status="in_play", score_home=0, score_away=2, minute=58)]
    match = w.find("Arsenal v Real Madrid", when=KICKOFF + timedelta(minutes=75))
    assert (match.status, match.score, match.minute) == ("in_play", (0, 2), 58)


def test_fallback_finished(w):
    _warm_then_down(w)
    w.claude.responses = [_web(status="finished", score_home=0, score_away=2)]
    with pytest.raises(FinishedMatch):
        w.find("Arsenal v Real Madrid", when=KICKOFF + timedelta(hours=3))


def test_fallback_maps_names_via_user_aliases(w):
    _warm_then_down(w)
    w.claude.responses = [
        _web(competition="PL", home="Arsenal", away="Man Utd", kickoff_utc="2026-12-20T16:30:00+00:00")
    ]
    match = w.find("Arsenal v Manchester United")
    assert match.away.id == 66


def test_fallback_with_cold_team_lists_maps_aliases_without_ids(w):
    w.api.down = True
    w.claude.responses = [_web(home="Arsenal", away="Man Utd", competition="PL", kickoff_utc="2026-12-20T16:30:00Z")]
    with pytest.raises(UnmappedTeam, match="Arsenal"):  # no team list to map "Arsenal" onto, and no [user] alias
        w.find("Arsenal v Man Utd")
    assert "Arsenal v Man Utd" in w.claude.calls[0]["prompt"]


def test_fallback_unmapped_name_stops(w):
    _warm_then_down(w)
    w.claude.responses = [_web(away="Wrexham AFC")]
    with pytest.raises(UnmappedTeam, match="Wrexham"):
        w.find("Arsenal")


def test_fallback_wrong_teams_stops(w):
    _warm_then_down(w)
    w.claude.responses = [_web(home="Chelsea", away="Liverpool")]
    with pytest.raises(FixtureSourceDown):
        w.find("Arsenal v Real Madrid")


@pytest.mark.parametrize(
    "response",
    [
        ClaudeFailed("Claude run failed: error_max_turns"),
        _web(urls=[]),
        _web(found=False),
        _web(competition="EL"),
        _web(kickoff_utc="not a date"),
    ],
)
def test_fallback_failures_stop(w, response):
    _warm_then_down(w)
    w.claude.responses = [response]
    with pytest.raises(FixtureSourceDown, match="football-data.org"):
        w.find("Arsenal v Real Madrid")


def test_fallback_respects_the_date(w):
    _warm_then_down(w)
    w.claude.responses = [_web()]
    with pytest.raises(NoMatchOnDate):
        w.find("Arsenal v Real Madrid", day=date(2026, 12, 10))


def test_fallback_outside_the_window(w):
    _warm_then_down(w)
    w.claude.responses = [_web(kickoff_utc="2027-02-01T20:00:00Z")]
    with pytest.raises(MatchNotFound):
        w.find("Arsenal v Real Madrid")


def test_fallback_is_never_cached(w):
    _warm_then_down(w)
    w.claude.responses = [_web(), _web()]
    w.find("Arsenal v Real Madrid")
    w.find("Arsenal v Real Madrid")
    assert len(w.claude.calls) == 2


def test_clean_not_found_does_not_fall_back(w):
    with pytest.raises(MatchNotFound):
        w.find("Arsenal v Chelsea")
    assert w.claude.calls == []
