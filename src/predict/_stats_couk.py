"""football-data.co.uk loader (ported from v1 `sources/football_data_couk.py`): played league Matches per season.

Main leagues live in one CSV per season (`mmz4281/2627/E0.csv`); the "extra" leagues in one CSV holding every
season (`new/AUT.csv`). Past seasons are cached forever, anything holding the current season for 6 h.
"""

import csv
import io
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from predict._stats_fit import WINDOW_SEASONS, Row
from predict.http import FOREVER, CachedHttp, SourceError

SOURCE = "football-data.co.uk"
BASE_URL = "https://football-data.co.uk"  # the www. host 302-redirects here
CURRENT_TTL = timedelta(hours=6)


@dataclass(frozen=True)
class League:
    code: str  # football-data.co.uk division code, also our league code in `data_as_of`
    name: str
    countries: tuple[str, ...]  # UEFA association codes whose clubs play in this league
    extra: bool = False  # one all-seasons file under new/
    top5: bool = False  # fit on 0.7·xG + 0.3·goals where xG exists; the rest on goals only


LEAGUES: dict[str, League] = {
    league.code: league
    for league in (
        League("E0", "Premier League", ("ENG",), top5=True),
        League("SP1", "La Liga", ("ESP",), top5=True),
        League("D1", "Bundesliga", ("GER",), top5=True),
        League("I1", "Serie A", ("ITA",), top5=True),
        League("F1", "Ligue 1", ("FRA",), top5=True),
        League("P1", "Primeira Liga", ("POR",)),
        League("N1", "Eredivisie", ("NED",)),
        League("B1", "Belgian Pro League", ("BEL",)),
        League("SC0", "Scottish Premiership", ("SCO",)),
        League("T1", "Süper Lig", ("TUR",)),
        League("G1", "Greek Super League", ("GRE",)),
        League("AUT", "Austrian Bundesliga", ("AUT",), extra=True),
        League("SWZ", "Swiss Super League", ("SUI", "LIE"), extra=True),
        League("DNK", "Danish Superliga", ("DEN",), extra=True),
        League("NOR", "Eliteserien", ("NOR",), extra=True),
        League("SWE", "Allsvenskan", ("SWE",), extra=True),
        League("POL", "Ekstraklasa", ("POL",), extra=True),
        League("ROU", "Romanian Superliga", ("ROU",), extra=True),
        League("FIN", "Veikkausliiga", ("FIN",), extra=True),
        League("IRL", "League of Ireland Premier Division", ("IRL",), extra=True),
    )
}
COUNTRY_LEAGUE = {country: league.code for league in LEAGUES.values() for country in league.countries}

# column -> fallbacks (main files use the first spelling, extra files the second)
_COLUMNS = {
    "date": ("Date",),
    "home": ("HomeTeam", "Home"),
    "away": ("AwayTeam", "Away"),
    "home_goals": ("FTHG", "HG"),
    "away_goals": ("FTAG", "AG"),
}


@dataclass(frozen=True)
class Loaded:
    rows: list[Row]  # played Matches on or before as_of, oldest first, with each league's seasons labelled
    fetched_at: datetime  # oldest network read among the files used
    stale: bool  # a file failed and an expired cached copy was used


def season_start(day: date) -> int:
    """Start year of the European season `day` falls in (seasons turn over on 1 July)."""
    return day.year if day.month >= 7 else day.year - 1


def load_league(http: CachedHttp, code: str, as_of: date) -> Loaded:
    """The league's played Matches up to `as_of`: the last WINDOW_SEASONS seasons plus the one before (which tells
    the fit who was promoted). Raises SourceError when a file fails with no cached copy."""
    league = LEAGUES[code]
    if league.extra:
        fetched = [_fetch(http, f"{BASE_URL}/new/{code}.csv", CURRENT_TTL)]
        files = [(None, f) for f in fetched if f is not None]
    else:
        current = season_start(as_of)
        files = []
        for start in range(current - WINDOW_SEASONS, current + 1):
            url = f"{BASE_URL}/mmz4281/{start % 100:02d}{(start + 1) % 100:02d}/{code}.csv"
            fetched_file = _fetch(http, url, CURRENT_TTL if start == current else FOREVER)
            if fetched_file is not None:
                files.append((str(start), fetched_file))
    rows: list[Row] = []
    for season, fetched_file in files:
        rows.extend(r for r in parse(fetched_file.value, season=season) if r.date <= as_of)
    if not files:
        raise SourceError(SOURCE, f"no {league.name} files")
    rows.sort(key=lambda r: r.date)
    return Loaded(
        rows,
        fetched_at=min(f.fetched_at for _, f in files),
        stale=any(f.stale for _, f in files),
    )


def _fetch(http: CachedHttp, url: str, ttl: timedelta):
    """None for a season file that does not exist (yet): HTTP 404."""
    try:
        return http.fetch_text(url, ttl=ttl, stale_ok=True)
    except SourceError as exc:
        if exc.detail == "HTTP 404":
            return None
        raise SourceError(SOURCE, exc.detail) from exc


def parse(body: str, *, season: str | None) -> list[Row]:
    """Played Matches in a co.uk CSV. `season` labels a one-season file; extra-league files carry a Season column."""
    reader = csv.DictReader(io.StringIO(body.lstrip("﻿")))
    fields = reader.fieldnames or []
    column = {}
    for key, spellings in _COLUMNS.items():
        found = next((s for s in spellings if s in fields), None)
        if found is None:
            raise SourceError(SOURCE, f"unexpected response: no {'/'.join(spellings)} column")
        column[key] = found
    if season is None and "Season" not in fields:
        raise SourceError(SOURCE, "unexpected response: no Season column")
    rows = []
    try:
        for raw in reader:
            value = {key: (raw.get(col) or "").strip() for key, col in column.items()}
            if not all(value.values()):
                continue  # not played yet, or a blank trailing line
            home_xg, away_xg = (raw.get("HxG") or "").strip(), (raw.get("AxG") or "").strip()
            rows.append(
                Row(
                    date=_date(value["date"]),
                    season=season if season is not None else (raw.get("Season") or "").strip(),
                    home=value["home"],
                    away=value["away"],
                    home_goals=int(value["home_goals"]),
                    away_goals=int(value["away_goals"]),
                    home_xg=float(home_xg) if home_xg and away_xg else None,
                    away_xg=float(away_xg) if home_xg and away_xg else None,
                )
            )
    except ValueError as exc:
        raise SourceError(SOURCE, f"unexpected response: {exc}") from exc
    return rows


def _date(text: str) -> date:
    """dd/mm/yyyy (older files: dd/mm/yy)."""
    year_format = "%y" if len(text.rsplit("/", 1)[-1]) == 2 else "%Y"
    return datetime.strptime(text, f"%d/%m/{year_format}").date()
