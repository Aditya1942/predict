"""stats loaders against recorded (trimmed) real football-data.co.uk and UEFA responses, through MockTransport."""

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from predict import _stats_couk as couk
from predict import _stats_uefa as uefa
from predict.http import CachedHttp, SourceError

FIXTURES = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)


class Served:
    def __init__(self, routes: dict[str, str]) -> None:
        self.routes = routes
        self.requests: list[httpx.Request] = []
        self.down = False
        self.t = NOW
        self.http = CachedHttp(
            httpx.Client(transport=httpx.MockTransport(self.handle)), db_path=":memory:", now=lambda: self.t
        )

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.down:
            raise httpx.ConnectError("down", request=request)
        body = self.routes.get(request.url.path)
        return httpx.Response(200, text=body) if body is not None else httpx.Response(404)


def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


# --- football-data.co.uk ---


def test_main_league_csv_with_xg():
    rows = couk.parse(fixture("couk/E0-2627.csv"), season="2026")
    assert len(rows) == 12
    first = rows[0]
    assert (first.date, first.home, first.away, first.home_goals, first.away_goals) == (
        date(2026, 8, 21),
        "Arsenal",
        "Coventry",
        3,
        0,
    )
    assert (first.home_xg, first.away_xg) == (1.88, 0.2)
    assert {r.season for r in rows} == {"2026"}


def test_main_league_csv_before_xg():
    rows = couk.parse(fixture("couk/E0-2526.csv"), season="2025")
    assert len(rows) == 8
    assert all(r.home_xg is None and r.away_xg is None for r in rows)


def test_extra_league_csv_uses_home_away_columns_and_season_column():
    rows = couk.parse(fixture("couk/AUT.csv"), season=None)
    assert len(rows) == 8
    assert {r.season for r in rows} == {"2025/2026", "2026/2027"}
    assert (rows[0].home, rows[0].away, rows[0].home_goals, rows[0].away_goals) == ("Wolfsberger AC", "Tirol", 2, 0)


def test_unexpected_csv_is_a_source_error():
    with pytest.raises(SourceError, match="unexpected response"):
        couk.parse("<html>maintenance</html>\n", season="2026")


def test_unplayed_rows_are_skipped():
    body = "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG\nE0,01/05/2027,Arsenal,Chelsea,,\nE0,01/05/27,Leeds,Hull,1,0\n"
    [row] = couk.parse(body, season="2026")
    assert (row.date, row.home) == (date(2027, 5, 1), "Leeds")


def test_load_league_fetches_four_seasons_and_caches_past_ones_forever():
    served = Served(
        {
            "/mmz4281/2526/E0.csv": fixture("couk/E0-2526.csv"),
            "/mmz4281/2627/E0.csv": fixture("couk/E0-2627.csv"),
        }
    )
    loaded = couk.load_league(served.http, "E0", NOW.date())
    assert [r.url.path for r in served.requests] == [f"/mmz4281/{y}/E0.csv" for y in ("2324", "2425", "2526", "2627")]
    assert served.requests[0].url.host == "football-data.co.uk"
    assert len(loaded.rows) == 20 and not loaded.stale
    assert loaded.rows == sorted(loaded.rows, key=lambda r: r.date)

    served.requests.clear()
    served.t += timedelta(hours=6, minutes=1)
    couk.load_league(served.http, "E0", NOW.date())
    # 404s are never cached, so the missing seasons are asked again; the stored past season is not
    assert [r.url.path for r in served.requests] == [f"/mmz4281/{y}/E0.csv" for y in ("2324", "2425", "2627")]


def test_load_league_filters_to_as_of():
    served = Served({"/mmz4281/2627/E0.csv": fixture("couk/E0-2627.csv")})
    loaded = couk.load_league(served.http, "E0", date(2026, 8, 22))
    assert max(r.date for r in loaded.rows) == date(2026, 8, 22)


def test_load_extra_league_reads_one_file():
    served = Served({"/new/AUT.csv": fixture("couk/AUT.csv")})
    loaded = couk.load_league(served.http, "AUT", NOW.date())
    assert [r.url.path for r in served.requests] == ["/new/AUT.csv"]
    assert len(loaded.rows) == 8


def test_load_league_down_serves_stale_copy_then_fails_cold():
    served = Served({"/new/AUT.csv": fixture("couk/AUT.csv")})
    couk.load_league(served.http, "AUT", NOW.date())
    served.t += timedelta(days=1)
    served.down = True
    assert couk.load_league(served.http, "AUT", NOW.date()).stale
    with pytest.raises(SourceError, match="football-data.co.uk"):
        couk.load_league(served.http, "SWZ", NOW.date())


# --- UEFA ---


def test_uefa_match_parsing():
    raw = json.loads(fixture("uefa/matches-2026-05.json"))
    results = [uefa.parse_match(m) for m in raw]
    assert all(r is not None for r in results)
    first = results[0]
    assert (first.date, first.home.name, first.away.name, first.home_goals, first.away_goals) == (
        date(2026, 5, 5),
        "Arsenal",
        "Atleti",
        1,
        0,
    )
    assert (first.home.country, first.season_year, first.competition, first.neutral) == ("ENG", 2026, "1", False)
    assert first.away.official == "Atlético de Madrid"
    finals = [r for r in results if r.neutral]
    assert [(r.home.name, r.away.name) for r in finals] == [
        ("Freiburg", "Aston Villa"),
        ("Crystal Palace", "Rayo Vallecano"),
        ("Paris", "Arsenal"),
    ]
    # the final went to penalties: the model uses the 90-minute score
    assert (finals[-1].home_goals, finals[-1].away_goals) == (1, 1)


def test_uefa_skips_unfinished_and_placeholder_matches():
    raw = json.loads(fixture("uefa/matches-2026-05.json"))[0]
    assert uefa.parse_match({**raw, "status": "UPCOMING"}) is None
    assert uefa.parse_match({**raw, "awayTeam": {**raw["awayTeam"], "isPlaceHolder": True}}) is None


def test_uefa_loader_pages_by_month_and_settles_past_months():
    raw = json.loads(fixture("uefa/matches-2026-05.json"))
    requests: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        q = request.url.params
        assert request.headers["user-agent"] == "predict"
        assert q.get_list("competitionId") == ["1", "14", "2019"]
        hits = [m for m in raw if q["fromDate"] <= m["kickOffTime"]["date"] <= q["toDate"]]
        return httpx.Response(200, json=hits[int(q["offset"]) : int(q["offset"]) + int(q["limit"])])

    t = [NOW]
    http = CachedHttp(httpx.Client(transport=httpx.MockTransport(handle)), db_path=":memory:", now=lambda: t[0])
    loaded = uefa.load_results(http, date(2026, 4, 1), NOW)
    assert len(loaded.results) == 9
    assert [r.url.params["fromDate"] for r in requests][:3] == ["2026-04-01", "2026-05-01", "2026-06-01"]
    assert requests[-1].url.params["fromDate"] == "2026-12-01"

    requests.clear()
    t[0] += timedelta(hours=25)
    uefa.load_results(http, date(2026, 4, 1), t[0])
    assert [r.url.params["fromDate"] for r in requests] == ["2026-12-01"]


def test_uefa_loader_down_and_cold_is_a_source_error():
    def handle(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    http = CachedHttp(httpx.Client(transport=httpx.MockTransport(handle)), db_path=":memory:", now=lambda: NOW)
    with pytest.raises(SourceError, match="UEFA"):
        uefa.load_results(http, date(2026, 11, 1), NOW)
