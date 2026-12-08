"""Download raw league-season files once into the raw cache. No TTL: `refresh=True` re-downloads.

The raw files are the cache (and the input of the data snapshot hash), so this uses plain httpx rather than the
CLI's SQLite-backed CachedHttp.
"""

import codecs
import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

from kevfit.paths import fdcouk_path, understat_path
from predict.domain import Competition
from predict.errors import SourceError

UNDERSTAT_URL = "https://understat.com/getLeagueData/{league}/{season}"
FDCOUK_URL = "https://www.football-data.co.uk/mmz4281/{code}/{division}.csv"
_UNDERSTAT_HEADERS = {"X-Requested-With": "XMLHttpRequest"}  # the endpoint refuses requests without it
UNDERSTAT_INTERVAL = 2.5  # seconds between Understat requests; there are only 60 of them

# Wayback fallback: Understat has served a maintenance page since ~2026-11-19. Its legacy league pages
# (`/league/<league>/<season>`) embed the same `teamsData` / `datesData` payload as `getLeagueData`.
WAYBACK_CDX = (
    "http://web.archive.org/cdx/search/cdx?url=understat.com/league/{league}/{season}"
    "&output=json&filter=statuscode:200&fl=timestamp,length"
)
WAYBACK_RAW = "http://web.archive.org/web/{ts}id_/https://understat.com/league/{league}/{season}"
WAYBACK_BEFORE = "20261119"  # only snapshots taken before the maintenance page
WAYBACK_MIN_BYTES = 15000  # smaller captures hold no embedded data
WAYBACK_TRIES = 3
WAYBACK_SETTLED_DAYS = 60  # unplayed fixtures are accepted only this long after the last one (abandoned season)
_EMBEDDED = re.compile(r"var\s+(\w+)\s*=\s*JSON\.parse\('([^']*)'\)")


@dataclass(frozen=True)
class Fetched:
    understat: Path
    fdcouk: Path
    downloaded: tuple[str, ...]  # "understat" / "fdcouk" for files actually downloaded this call
    failed: tuple[SourceError, ...] = ()  # one source failing does not stop the other


class Fetcher:
    def __init__(
        self,
        client: httpx.Client,
        raw: Path,
        *,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client
        self._raw = raw
        self._sleep = sleep
        self._clock = clock
        self._last_understat: float | None = None

    def fetch(self, league: Competition, season: int, *, refresh: bool = False, wayback: bool = False) -> Fetched:
        """Both raw files of a league-season, downloading only what is missing (or everything with `refresh`).
        `wayback`: take Understat from the newest complete Wayback snapshot before the outage instead of the live
        site; the file records the snapshot under `source`."""
        u_path = understat_path(self._raw, league, season)
        f_path = fdcouk_path(self._raw, league, season)
        downloaded: list[str] = []
        failed: list[SourceError] = []
        for name, path, download in (
            ("understat", u_path, self._understat_wayback if wayback else self._understat),
            ("fdcouk", f_path, self._fdcouk),
        ):
            if not refresh and path.exists():
                continue
            try:
                _write(path, download(league, season))
            except SourceError as exc:
                failed.append(exc)
                continue
            downloaded.append(name)
        return Fetched(u_path, f_path, tuple(downloaded), tuple(failed))

    def _understat(self, league: Competition, season: int) -> str:
        self._throttle()
        url = UNDERSTAT_URL.format(league=league.understat_league, season=season)
        body = self._get("understat", url, _UNDERSTAT_HEADERS)
        try:
            payload = json.loads(body)
        except ValueError as exc:  # maintenance mode answers HTTP 200 with an HTML page
            raise SourceError("understat", f"{league.value} {season}: not JSON (maintenance page?)") from exc
        if not isinstance(payload, dict) or "teams" not in payload or "dates" not in payload:
            raise SourceError("understat", f"{league.value} {season}: missing teams/dates")
        return body

    def _understat_wayback(self, league: Competition, season: int) -> str:
        name = league.understat_league
        self._throttle()
        cdx = self._get("wayback", WAYBACK_CDX.format(league=name, season=season), None)
        try:
            rows = json.loads(cdx or "[[]]")[1:]
        except ValueError as exc:
            raise SourceError("wayback", f"{league.value} {season}: bad CDX answer") from exc
        stamps = sorted(
            (ts for ts, size in rows if ts < WAYBACK_BEFORE and int(size) > WAYBACK_MIN_BYTES), reverse=True
        )
        if not stamps:
            raise SourceError("wayback", f"{league.value} {season}: no Wayback snapshot of the Understat league page")
        problems = []
        for ts in stamps[:WAYBACK_TRIES]:
            self._throttle()
            url = WAYBACK_RAW.format(ts=ts, league=name, season=season)
            try:
                payload = parse_league_page(self._get("wayback", url, None))
                check_complete(payload["dates"], ts)
            except SourceError as exc:
                problems.append(f"{ts}: {exc.args[-1] if exc.args else exc}")
                continue
            payload["source"] = {"wayback": ts, "url": url}
            return json.dumps(payload, ensure_ascii=False)
        raise SourceError("wayback", f"{league.value} {season}: no usable snapshot ({'; '.join(problems)})")

    def _fdcouk(self, league: Competition, season: int) -> str:
        code = f"{season % 100:02d}{(season + 1) % 100:02d}"
        body = self._get("football-data.co.uk", FDCOUK_URL.format(code=code, division=league.couk_division), None)
        body = body.lstrip("﻿")
        if not body.startswith("Div,"):
            raise SourceError("football-data.co.uk", f"{league.value} {season}: not a results CSV")
        return body

    def _get(self, source: str, url: str, headers: dict | None) -> str:
        try:
            response = self._client.get(url, headers=headers, follow_redirects=True)
        except httpx.HTTPError as exc:
            raise SourceError(source, str(exc) or type(exc).__name__) from exc
        if not response.is_success:
            raise SourceError(source, f"HTTP {response.status_code} for {url}")
        return response.text

    def _throttle(self) -> None:
        if self._last_understat is not None:
            wait = UNDERSTAT_INTERVAL - (self._clock() - self._last_understat)
            if wait > 0:
                self._sleep(wait)
        self._last_understat = self._clock()


def _write(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_text(body, encoding="utf-8")
    tmp.replace(path)


def _unescape(raw: str) -> str:
    """The page's `JSON.parse('\\x7B…')` literal → JSON text. `\\xNN` escapes are UTF-8 bytes."""
    text = codecs.decode(raw, "unicode_escape")
    try:
        return text.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text


def parse_league_page(html: str) -> dict:
    """`{teams, dates}` (the `getLeagueData` shape) from a legacy Understat league page."""
    found = {name: raw for name, raw in _EMBEDDED.findall(html)}
    if "teamsData" not in found or "datesData" not in found:
        raise SourceError("wayback", "page has no embedded teamsData/datesData")
    try:
        return {"teams": json.loads(_unescape(found["teamsData"])), "dates": json.loads(_unescape(found["datesData"]))}
    except ValueError as exc:
        raise SourceError("wayback", f"embedded JSON does not parse: {exc}") from exc


def check_complete(dates: list[dict], snapshot: str) -> None:
    """A finished season: every fixture played, or the snapshot is long after the last fixture (abandoned
    Matches, e.g. Ligue 1 2019/20, stay unplayed forever)."""
    from datetime import datetime, timedelta

    unplayed = [m for m in dates if not m["isResult"]]
    if not dates:
        raise SourceError("wayback", "no fixtures")
    if not unplayed:
        return
    last = max(datetime.strptime(m["datetime"], "%Y-%m-%d %H:%M:%S") for m in dates)
    taken = datetime.strptime(snapshot[:8], "%Y%m%d")
    if taken < last + timedelta(days=WAYBACK_SETTLED_DAYS):
        raise SourceError("wayback", f"mid-season capture ({len(unplayed)} of {len(dates)} fixtures unplayed)")
