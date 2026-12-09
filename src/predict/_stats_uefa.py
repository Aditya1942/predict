"""UEFA match API loader: finished UCL, UEL and UECL results (qualifiers included) from `match.uefa.com/v5/matches`.

Fetched in calendar-month chunks, paged. A month that ended (plus a few days' grace) before `as_of` is settled:
any copy fetched after it settled is kept forever. The current month is cached for 24 h. Bodies are large
(~40 KB per Match), so monthly chunks keep the daily refetch to one month.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from predict.http import CachedHttp, SourceError

SOURCE = "UEFA"
URL = "https://match.uefa.com/v5/matches"
COMPETITIONS = ("1", "14", "2019")  # Champions League, Europa League, Conference League
CURRENT_TTL = timedelta(hours=24)
SETTLE = timedelta(days=3)  # late corrections to a month's results
PAGE = 100
HEADERS = {"User-Agent": "predict"}  # the CDN refuses python-* user agents


@dataclass(frozen=True)
class Club:
    id: str
    name: str  # internationalName, e.g. "Bayern München"
    official: str  # displayOfficialName, e.g. "FC Bayern München"
    country: str  # UEFA association code, e.g. "GER"


@dataclass(frozen=True)
class Result:
    date: date
    competition: str
    season_year: int  # UEFA's season key: the end year (2027 = 2026/27)
    home: Club
    away: Club
    home_goals: int  # score.regular: 90 minutes plus stoppage
    away_goals: int
    neutral: bool  # final, or played outside the home club's country


@dataclass(frozen=True)
class Loaded:
    results: list[Result]  # oldest first, on or before as_of
    fetched_at: datetime
    stale: bool


def load_results(http: CachedHttp, start: date, as_of: datetime) -> Loaded:
    """Finished results from `start` to `as_of`. Raises SourceError when a chunk fails with no cached copy."""
    results: dict[str, Result] = {}
    fetched_at: list[datetime] = []
    stale = False
    month = date(start.year, start.month, 1)
    while month <= as_of.date():
        following = date(month.year + month.month // 12, month.month % 12 + 1, 1)
        settled_at = datetime.combine(following, time(), tzinfo=UTC) + SETTLE
        ttl = as_of - settled_at if as_of > settled_at else CURRENT_TTL
        offset = 0
        while True:
            params = {
                "competitionId": list(COMPETITIONS),
                "fromDate": month.isoformat(),
                "toDate": (following - timedelta(days=1)).isoformat(),
                "status": "FINISHED",
                "order": "ASC",
                "limit": str(PAGE),
                "offset": str(offset),
            }
            try:
                got = http.fetch_json(URL, ttl=ttl, params=params, headers=HEADERS, stale_ok=True)
            except SourceError as exc:
                raise SourceError(SOURCE, exc.detail) from exc
            fetched_at.append(got.fetched_at)
            stale = stale or got.stale
            page = got.value if isinstance(got.value, list) else []
            for raw in page:
                result = parse_match(raw)
                if result is not None and result.date <= as_of.date():
                    results[raw["id"]] = result
            if len(page) < PAGE:
                break
            offset += PAGE
        month = following
    if not fetched_at:
        raise SourceError(SOURCE, "nothing requested")
    return Loaded(sorted(results.values(), key=lambda r: r.date), min(fetched_at), stale)


def parse_match(raw: dict[str, Any]) -> Result | None:
    """None for anything that is not a finished club Match with a 90-minute score."""
    try:
        if raw.get("status") != "FINISHED":
            return None
        regular = raw["score"]["regular"]
        home, away = _club(raw["homeTeam"]), _club(raw["awayTeam"])
        if home is None or away is None:
            return None
        stadium_country = (raw.get("stadium") or {}).get("countryCode")
        final = (raw.get("round") or {}).get("mode") == "FINAL"
        return Result(
            date=date.fromisoformat(raw["kickOffTime"]["date"]),
            competition=str(raw["competition"]["id"]),
            season_year=int(raw["seasonYear"]),
            home=home,
            away=away,
            home_goals=int(regular["home"]),
            away_goals=int(regular["away"]),
            neutral=final or (stadium_country is not None and stadium_country != home.country),
        )
    except (KeyError, TypeError, ValueError):
        return None


def _club(raw: dict[str, Any]) -> Club | None:
    if raw.get("isPlaceHolder") or raw.get("typeIsNational"):
        return None
    official = ((raw.get("translations") or {}).get("displayOfficialName") or {}).get("EN") or raw["internationalName"]
    return Club(str(raw["id"]), raw["internationalName"], official, raw.get("countryCode") or "")
