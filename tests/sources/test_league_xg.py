from datetime import UTC, datetime

import httpx
import pytest

from predict.domain import Competition, MatchRecord
from predict.errors import SourceError
from predict.http import CachedHttp
from predict.sources.football_data_couk import FootballDataCoUk
from predict.sources.league_xg import UnderstatWithBackup
from predict.store import Store
from predict.teams import Aliases

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)

# The 2026/27 layout: real xG columns, kickoff times in UK time. One Match still to be played (no score).
WITH_XG = (
    "﻿Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HxG,AxG,HS,AS,HST,AST\n"
    "E0,22/08/2026,12:30,Hull,Man City,2,0,H,0.81,2.40,8,20,3,7\n"
    "E0,06/12/2026,15:00,Arsenal,Chelsea,1,1,D,1.51,0.92,14,9,5,3\n"
    "E0,13/12/2026,15:00,Arsenal,Hull,,,,,,,,,\n"
)
# Older seasons have no xG columns.
NO_XG = "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HS,AS\nE0,10/05/2026,16:00,Arsenal,Man City,0,2,A,9,11\n"


def couk_over(body: str) -> tuple[FootballDataCoUk, list[httpx.Request]]:
    requests: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text=body)

    client = httpx.Client(transport=httpx.MockTransport(handle))
    return FootballDataCoUk(CachedHttp(Store(":memory:"), client, now=lambda: NOW, sleep=lambda s: None)), requests


def test_couk_league_matches_reads_played_matches_with_xg_and_utc_kickoffs():
    couk, requests = couk_over(WITH_XG)
    records = couk.league_matches(Competition.PL, 2026)
    assert str(requests[0].url) == "https://www.football-data.co.uk/mmz4281/2627/E0.csv"
    assert [(r.home_name, r.away_name, r.home_goals, r.away_goals) for r in records] == [
        ("Hull", "Man City", 2, 0),
        ("Arsenal", "Chelsea", 1, 1),
    ]
    assert (records[0].home_xg, records[0].away_xg) == (0.81, 2.40)
    assert records[0].kickoff == datetime(2026, 8, 22, 11, 30, tzinfo=UTC)  # 12:30 BST
    assert records[1].kickoff == datetime(2026, 12, 6, 15, 0, tzinfo=UTC)  # 15:00 GMT
    assert all(r.source == "football-data.co.uk" for r in records)


def test_couk_league_matches_without_xg_columns_leave_xg_unset():
    couk, _ = couk_over(NO_XG)
    [record] = couk.league_matches(Competition.PL, 2025)
    assert (record.home_xg, record.away_xg) == (None, None)


def test_couk_league_matches_needs_the_result_columns():
    couk, _ = couk_over("Div,Date,HomeTeam\nE0,01/01/2027,Arsenal\n")
    with pytest.raises(SourceError, match="football-data.co.uk"):
        couk.league_matches(Competition.PL, 2026)


class FakeUnderstat:
    def __init__(self, *, down: bool) -> None:
        self.down = down

    def league_matches(self, comp: Competition, season: int) -> list[MatchRecord]:
        if self.down:
            raise SourceError("understat.com", "invalid JSON")
        return [_record("Manchester City", "Arsenal", source="understat")]


class FakeCouk:
    def __init__(self) -> None:
        self.calls: list[tuple[Competition, int]] = []

    def league_matches(self, comp: Competition, season: int) -> list[MatchRecord]:
        self.calls.append((comp, season))
        return [_record("Man City", "Arsenal", source="football-data.co.uk")]


def _record(home: str, away: str, *, source: str) -> MatchRecord:
    return MatchRecord(
        kickoff=NOW,
        competition=Competition.PL,
        home_name=home,
        away_name=away,
        home_goals=1,
        away_goals=0,
        source=source,
    )


ALIASES = Aliases(source={"football_data_couk": {"man city": "Manchester City"}})


def test_understat_answers_when_it_is_up_and_the_backup_is_not_asked():
    couk = FakeCouk()
    records = UnderstatWithBackup(FakeUnderstat(down=False), couk, ALIASES).league_matches(Competition.PL, 2026)
    assert [r.source for r in records] == ["understat"]
    assert couk.calls == []


def test_when_understat_fails_the_backup_answers_with_understat_team_names():
    couk = FakeCouk()
    records = UnderstatWithBackup(FakeUnderstat(down=True), couk, ALIASES).league_matches(Competition.PL, 2026)
    assert couk.calls == [(Competition.PL, 2026)]
    assert [(r.home_name, r.away_name, r.source) for r in records] == [
        ("Manchester City", "Arsenal", "football-data.co.uk")
    ]


def test_when_both_fail_the_error_names_both():
    class DownCouk(FakeCouk):
        def league_matches(self, comp: Competition, season: int) -> list[MatchRecord]:
            raise SourceError("football-data.co.uk", "HTTP 503")

    with pytest.raises(SourceError, match="invalid JSON.*HTTP 503"):
        UnderstatWithBackup(FakeUnderstat(down=True), DownCouk(), ALIASES).league_matches(Competition.PL, 2026)
