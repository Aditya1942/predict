"""upcoming: the Upcoming Matches table (`upcoming_matches` in the Postgres Database), for picking a Match in a UI.

Source: fixturedownload.com JSON feeds (robots.txt allows `/feed/`), fetched with Obscura
(`obscura fetch <url> --dump original`). One feed per Competition holds the whole season; rows with a score are
dropped, as are rows before `since`. A round whose kickoffs all share one time of day carries the feed's
placeholder time, so its rows are marked `kickoff_provisional` (the date is right, the time is not).

Team names are mapped onto canonical football-data.org names (`names.Aliases.map_source_name`, source
"fixturedownload"); an unmappable name keeps NULL in `home`/`away`, never stops the sync.
"""

import json
import subprocess
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from datetime import UTC, datetime

from predict.db import Database
from predict.errors import Stop

SOURCE = "fixturedownload"
SEASON = "2026-27"
FEED_URL = "https://fixturedownload.com/feed/json/{slug}"
# football-data.org Competition code -> fixturedownload feed slug
FEEDS: dict[str, str] = {
    "PL": "epl-2026",
    "PD": "la-liga-2026",
    "BL1": "bundesliga-2026",
    "SA": "serie-a-2026",
    "FL1": "ligue-1-2026",
    "CL": "champions-league-2026",
}

_COLUMNS = (
    "source_match_id competition season round stage kickoff kickoff_provisional home away home_source away_source venue"
).split()


@dataclass(frozen=True)
class UpcomingMatch:
    source_match_id: str
    competition: str
    season: str
    round: int | None
    stage: str | None
    kickoff: datetime  # aware, UTC
    kickoff_provisional: bool
    home: str | None
    away: str | None
    home_source: str
    away_source: str
    venue: str | None


class SyncFailed(Stop): ...


# --- fetching ---------------------------------------------------------------------------------------------------

Fetch = Callable[[str], str]


def obscura_fetch(obscura: str, timeout: int = 60) -> Fetch:
    """A fetcher that returns the raw response body of `url` via `obscura fetch --dump original`."""

    def fetch(url: str) -> str:
        try:
            done = subprocess.run(
                [obscura, "fetch", url, "--dump", "original", "--timeout", str(timeout)],
                capture_output=True,
                text=True,
                timeout=timeout + 15,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise SyncFailed(f"obscura fetch {url} failed: {exc}") from exc
        if done.returncode != 0 or not done.stdout.strip():
            raise SyncFailed(f"obscura fetch {url} failed: {done.stderr.strip()[-300:] or 'empty body'}")
        return done.stdout

    return fetch


# --- parsing ----------------------------------------------------------------------------------------------------


def parse_feed(body: str, competition: str, since: datetime) -> list[UpcomingMatch]:
    """Unplayed feed rows kicking off at or after `since`, with provisional kickoffs marked. Names unmapped."""
    try:
        rows = json.loads(body)
        if not isinstance(rows, list):
            raise ValueError(f"expected a JSON array, got {type(rows).__name__}")
        parsed = [_row(r, competition) for r in rows if r.get("HomeTeamScore") is None]
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise SyncFailed(f"fixturedownload {competition} feed: unexpected data ({exc})") from exc
    provisional = _placeholder_rounds(parsed)
    return [
        replace(m, kickoff_provisional=(m.round, m.stage) in provisional)
        for m in sorted(parsed, key=lambda m: (m.kickoff, m.source_match_id))
        if m.kickoff >= since
    ]


def _row(raw: dict, competition: str) -> UpcomingMatch:
    kickoff = datetime.strptime(raw["DateUtc"], "%Y-%m-%d %H:%M:%SZ").replace(tzinfo=UTC)
    return UpcomingMatch(
        source_match_id=str(raw["MatchNumber"]),
        competition=competition,
        season=SEASON,
        round=raw.get("RoundNumber"),
        stage=raw.get("Group") or None,
        kickoff=kickoff,
        kickoff_provisional=False,
        home=None,
        away=None,
        home_source=str(raw["HomeTeam"]).strip(),
        away_source=str(raw["AwayTeam"]).strip(),
        venue=(raw.get("Location") or None),
    )


def _placeholder_rounds(matches: Iterable[UpcomingMatch]) -> set[tuple[int | None, str | None]]:
    """Rounds (of 3+ matches) whose kickoffs all share one time of day: the feed's not-yet-scheduled default."""
    times: dict[tuple[int | None, str | None], set] = defaultdict(set)
    counts: dict[tuple[int | None, str | None], int] = defaultdict(int)
    for m in matches:
        key = (m.round, m.stage)
        times[key].add(m.kickoff.timetz())
        counts[key] += 1
    return {k for k, t in times.items() if len(t) == 1 and counts[k] >= 3}


def map_names(
    matches: list[UpcomingMatch], canonical: Iterable[str], map_name: Callable[[str, Iterable[str]], str | None]
) -> list[UpcomingMatch]:
    names = list(canonical)
    cache: dict[str, str | None] = {}

    def one(n: str) -> str | None:
        if n not in cache:
            cache[n] = map_name(n, names)
        return cache[n]

    return [replace(m, home=one(m.home_source), away=one(m.away_source)) for m in matches]


# --- storage ----------------------------------------------------------------------------------------------------


class UpcomingStore:
    def __init__(self, db: Database) -> None:
        self._db = db

    def replace_competition(
        self, competition: str, matches: list[UpcomingMatch], since: datetime, scraped_at: datetime
    ) -> None:
        """Upsert `matches`; delete this Competition's rows from `since` on that the feed no longer lists
        (played, moved before `since`, or dropped)."""
        with self._db.connect() as conn:
            conn.execute(
                "DELETE FROM upcoming_matches WHERE source = %s AND competition = %s AND season = %s AND kickoff >= %s"
                " AND NOT (source_match_id = ANY(%s))",
                (SOURCE, competition, SEASON, since, [m.source_match_id for m in matches]),
            )
            with conn.cursor() as cur:
                cur.executemany(
                    f"INSERT INTO upcoming_matches (source, {', '.join(_COLUMNS)}, scraped_at)"
                    f" VALUES (%s, {', '.join(['%s'] * len(_COLUMNS))}, %s)"
                    " ON CONFLICT (source, competition, season, source_match_id) DO UPDATE SET "
                    + ", ".join(f"{c} = excluded.{c}" for c in [*_COLUMNS[3:], "scraped_at"]),
                    [(SOURCE, *_values(m), scraped_at) for m in matches],
                )

    def list(
        self, *, since: datetime, until: datetime | None = None, competition: str | None = None
    ) -> list[UpcomingMatch]:
        sql = f"SELECT {', '.join(_COLUMNS)} FROM upcoming_matches WHERE kickoff >= %s"
        params: list = [since]
        if until is not None:
            sql += " AND kickoff < %s"
            params.append(until)
        if competition is not None:
            sql += " AND competition = %s"
            params.append(competition)
        sql += " ORDER BY kickoff, competition, source_match_id"
        with self._db.connect() as conn:
            return [_from_row(r) for r in conn.execute(sql, params)]


def _values(m: UpcomingMatch) -> tuple:
    return (
        m.source_match_id, m.competition, m.season, m.round, m.stage, m.kickoff,
        m.kickoff_provisional, m.home, m.away, m.home_source, m.away_source, m.venue,
    )  # fmt: skip


def _from_row(r: tuple) -> UpcomingMatch:
    return UpcomingMatch(**dict(zip(_COLUMNS, r, strict=True)))


# --- sync -------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SyncReport:
    competition: str
    stored: int
    provisional: int
    unmapped: tuple[str, ...]


def sync(
    store: UpcomingStore,
    *,
    fetch: Fetch,
    canonical: Callable[[str], Iterable[str]],
    map_name: Callable[[str, Iterable[str]], str | None],
    since: datetime,
    now: datetime,
    competitions: Iterable[str] = FEEDS,
) -> list[SyncReport]:
    """Fetch, parse, map and store each Competition's upcoming Matches. A failing feed stops before any write
    for that Competition; earlier Competitions stay stored."""
    reports = []
    for code in competitions:
        matches = parse_feed(fetch(FEED_URL.format(slug=FEEDS[code])), code, since)
        matches = map_names(matches, canonical(code), map_name)
        store.replace_competition(code, matches, since, now)
        unmapped = sorted(
            {m.home_source for m in matches if m.home is None} | {m.away_source for m in matches if m.away is None}
        )
        reports.append(SyncReport(code, len(matches), sum(m.kickoff_provisional for m in matches), tuple(unmapped)))
    return reports
