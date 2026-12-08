import httpx

from kevfit.sources import Fetcher
from predict.domain import Competition
from predict.errors import SourceError
from tests.kevfit.builders import couk_modern, understat

PL = Competition.PL
GOOD_US = understat(
    [{"id": "1", "home": "A", "away": "B", "home_id": "1", "away_id": "2", "datetime": "2025-08-16 14:00:00"}]
)
GOOD_CSV = "﻿" + couk_modern([("16/08/2025", "A", "B", 1, 0)])


def _client(routes: dict[str, httpx.Response], calls: list[str]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        for fragment, response in routes.items():
            if fragment in str(request.url):
                return response
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_fetch_writes_both_files_once_then_uses_cache(tmp_path):
    calls: list[str] = []
    client = _client(
        {
            "understat.com/getLeagueData/EPL/2025": httpx.Response(200, text=GOOD_US),
            "mmz4281/2526/E0.csv": httpx.Response(200, text=GOOD_CSV),
        },
        calls,
    )
    fetcher = Fetcher(client, tmp_path, sleep=lambda s: None)
    got = fetcher.fetch(PL, 2025)
    assert got.downloaded == ("understat", "fdcouk")
    assert got.understat.read_text() == GOOD_US
    assert got.fdcouk.read_text().startswith("Div,")  # BOM stripped
    assert fetcher.fetch(PL, 2025).downloaded == ()
    assert len(calls) == 2
    assert fetcher.fetch(PL, 2025, refresh=True).downloaded == ("understat", "fdcouk")


def test_maintenance_page_is_reported_not_saved_and_does_not_stop_football_data(tmp_path):
    client = _client(
        {
            "understat.com": httpx.Response(200, text="<html>We will come back soon</html>"),
            "football-data": httpx.Response(200, text=GOOD_CSV),
        },
        [],
    )
    got = Fetcher(client, tmp_path, sleep=lambda s: None).fetch(PL, 2014)
    [error] = got.failed
    assert isinstance(error, SourceError) and "maintenance" in str(error)
    assert got.downloaded == ("fdcouk",)
    assert not list(tmp_path.rglob("*.json"))


def test_understat_requests_are_spaced(tmp_path):
    client = _client(
        {"understat.com": httpx.Response(200, text=GOOD_US), "football-data": httpx.Response(200, text=GOOD_CSV)}, []
    )
    slept: list[float] = []
    fetcher = Fetcher(client, tmp_path, sleep=slept.append, clock=lambda: 100.0)
    fetcher.fetch(PL, 2024)
    fetcher.fetch(PL, 2025)
    assert slept == [2.5]


def _page(payload_json: str, name: str = "Atlético") -> str:
    """A legacy Understat league page: JSON.parse literals with every byte \\x-escaped (UTF-8)."""
    import json as _json

    data = _json.loads(payload_json)
    for team in data["teams"].values():
        team["title"] = name if team["title"] == "A" else team["title"]
    for m in data["dates"]:
        m["h"]["title"] = name if m["h"]["title"] == "A" else m["h"]["title"]

    def lit(obj) -> str:
        return "".join(f"\\x{b:02X}" for b in _json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    return (
        f"<script>var datesData = JSON.parse('{lit(data['dates'])}');\n"
        f"var teamsData = JSON.parse('{lit(data['teams'])}');</script>" + " " * 20000
    )


def _cdx(*stamps: str) -> str:
    import json as _json

    return _json.dumps([["timestamp", "length"]] + [[ts, "160000"] for ts in stamps])


def test_wayback_takes_newest_complete_snapshot_before_outage(tmp_path):
    import json as _json

    calls: list[str] = []
    client = _client(
        {
            "cdx/search": httpx.Response(200, text=_cdx("20250101000000", "20250901000000", "20261201000000")),
            "web/20250901000000id_": httpx.Response(200, text=_page(GOOD_US)),
            "mmz4281": httpx.Response(200, text=GOOD_CSV),
        },
        calls,
    )
    got = Fetcher(client, tmp_path, sleep=lambda s: None).fetch(PL, 2025, wayback=True)
    assert got.failed == () and "understat" in got.downloaded
    body = _json.loads(got.understat.read_text())
    assert body["source"]["wayback"] == "20250901000000"  # 2026-12 capture is after the outage: skipped
    assert body["dates"][0]["h"]["title"] == "Atlético"  # escaped UTF-8 decoded
    assert not any("getLeagueData" in c for c in calls)
    from kevfit.matches import parse_understat

    assert parse_understat(got.understat.read_text())[0].home == "Atlético"


def test_wayback_refuses_mid_season_captures(tmp_path):
    mid = understat(
        [
            {"id": "1", "home": "A", "away": "B", "home_id": "1", "away_id": "2", "datetime": "2025-08-16 14:00:00"},
            {
                "id": "2",
                "home": "B",
                "away": "A",
                "home_id": "2",
                "away_id": "1",
                "datetime": "2026-05-16 14:00:00",
                "played": False,
            },
        ]
    )
    client = _client(
        {
            "cdx/search": httpx.Response(200, text=_cdx("20251001000000")),
            "web/20251001000000id_": httpx.Response(200, text=_page(mid)),
            "mmz4281": httpx.Response(200, text=GOOD_CSV),
        },
        [],
    )
    got = Fetcher(client, tmp_path, sleep=lambda s: None).fetch(PL, 2025, wayback=True)
    assert len(got.failed) == 1 and "mid-season" in str(got.failed[0])
    assert not got.understat.exists()


def test_wayback_accepts_abandoned_fixtures_long_after_the_season():
    from kevfit.sources import check_complete

    dates = [
        {"isResult": True, "datetime": "2019-08-10 19:00:00"},
        {"isResult": False, "datetime": "2020-05-23 19:00:00"},
    ]
    check_complete(dates, "20250101000000")
