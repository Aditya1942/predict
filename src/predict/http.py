"""CachedHttp: GET with a SQLite response cache under `~/.predict/cache/`, per-call lifetimes and per-host throttle.

Every source takes one CachedHttp; tests swap the httpx transport for `MockTransport`, and the clock is injected.

- `ttl` is per call; `FOREVER` never expires. Nothing is evicted.
- `live=True` marks a live cache (fixtures, dossier, Second Opinion): `fresh=True` (`--fresh`) skips reading it,
  and the new response still replaces it.
- `stale_ok=True` on `fetch_*`: when the source fails, return the last cached body of any age, flagged `stale`.
- Only successful, parseable bodies are cached; `check` (fetch_json/get_json) can reject a parsed body by raising
  SourceError (e.g. an API reporting errors on HTTP 200), which then counts as a source failure.
  Headers (API keys) are never part of the cache key.
- `before_request` (fetch_json) runs only when a network call is about to be made. A fresh cache hit skips it.
"""

import json
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx

FOREVER = timedelta.max


class SourceError(Exception):
    """A data source failed or returned something unusable. `source` is the host."""

    def __init__(self, source: str, detail: str) -> None:
        super().__init__(f"{source}: {detail}")
        self.source = source
        self.detail = detail


@dataclass(frozen=True)
class Fetched[T]:
    value: T
    fetched_at: datetime  # when the body came off the network
    stale: bool  # True when the source failed and an expired cached body was served


class CachedHttp:
    def __init__(
        self,
        client: httpx.Client,
        *,
        db_path: Path | str,
        now: Callable[[], datetime],
        sleep: Callable[[float], None] = time.sleep,
        fresh: bool = False,
    ) -> None:
        self._client = client
        self._cache = _Cache(db_path)
        self._now = now
        self._sleep = sleep
        self._fresh = fresh
        self._last_request: dict[str, datetime] = {}

    def get_text(self, url: str, *, ttl: timedelta, **opts: Any) -> str:
        return self.fetch_text(url, ttl=ttl, **opts).value

    def get_json(self, url: str, *, ttl: timedelta, **opts: Any) -> Any:
        """Like get_text, but the body must be JSON; anything else raises SourceError and is not cached."""
        return self.fetch_json(url, ttl=ttl, **opts).value

    def fetch_text(
        self,
        url: str,
        *,
        ttl: timedelta,
        params: dict | None = None,
        headers: dict | None = None,
        min_interval: float = 0.0,
        live: bool = False,
        stale_ok: bool = False,
    ) -> Fetched[str]:
        return self._fetch(url, ttl, params, headers, min_interval, live, stale_ok, parse=str)

    def fetch_json(
        self,
        url: str,
        *,
        ttl: timedelta,
        params: dict | None = None,
        headers: dict | None = None,
        min_interval: float = 0.0,
        live: bool = False,
        stale_ok: bool = False,
        check: Callable[[Any], None] | None = None,
        before_request: Callable[[], None] | None = None,
    ) -> Fetched[Any]:
        return self._fetch(
            url,
            ttl,
            params,
            headers,
            min_interval,
            live,
            stale_ok,
            parse=json.loads,
            check=check,
            before_request=before_request,
        )

    def is_fresh(self, url: str, *, ttl: timedelta, params: dict | None = None, live: bool = False) -> bool:
        """True when the next fetch of this URL would be served from a fresh cache entry."""
        cached = self._cache.get(_cache_key(url, params))
        if cached is None or (live and self._fresh):
            return False
        return self._now() - cached[1] < ttl

    def _fetch[T](
        self,
        url: str,
        ttl: timedelta,
        params: dict | None,
        headers: dict | None,
        min_interval: float,
        live: bool,
        stale_ok: bool,
        *,
        parse: Callable[[str], T],
        check: Callable[[T], None] | None = None,
        before_request: Callable[[], None] | None = None,
    ) -> Fetched[T]:
        key = _cache_key(url, params)
        host = httpx.URL(url).host
        cached = self._cache.get(key)
        if cached is not None and not (live and self._fresh):
            body, fetched_at = cached
            if self._now() - fetched_at < ttl:
                try:
                    return Fetched(_parsed(host, body, parse), fetched_at, stale=False)
                except SourceError:
                    pass  # e.g. cached by get_text, now read as JSON: refetch
        try:
            if before_request is not None:
                before_request()
            body = self._request(host, url, params, headers, min_interval)
            value = _parsed(host, body, parse)  # validate before caching a bad body
            if check is not None:
                check(value)
        except SourceError:
            if stale_ok and cached is not None:
                try:
                    return Fetched(_parsed(host, cached[0], parse), cached[1], stale=True)
                except SourceError:
                    pass
            raise
        fetched_at = self._now()
        self._cache.put(key, body, fetched_at)
        return Fetched(value, fetched_at, stale=False)

    def _request(self, host: str, url: str, params: dict | None, headers: dict | None, min_interval: float) -> str:
        self._throttle(host, min_interval)
        try:
            response = self._client.get(url, params=params, headers=headers)
        except httpx.HTTPError as exc:
            raise SourceError(host, str(exc) or type(exc).__name__) from exc
        if not response.is_success:
            raise SourceError(host, f"HTTP {response.status_code}")
        return response.text

    def _throttle(self, host: str, min_interval: float) -> None:
        last = self._last_request.get(host)
        if last is not None and min_interval > 0:
            wait = min_interval - (self._now() - last).total_seconds()
            if wait > 0:
                self._sleep(wait)
        self._last_request[host] = self._now()


class _Cache:
    """One row per cache key: the latest successful body and when it was fetched."""

    def __init__(self, path: Path | str) -> None:
        location = str(path)
        if location != ":memory:":
            Path(location).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(location)
        with self._conn:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS http_cache"
                " (key TEXT PRIMARY KEY, body TEXT NOT NULL, fetched_at TEXT NOT NULL)"
            )

    def get(self, key: str) -> tuple[str, datetime] | None:
        row = self._conn.execute("SELECT body, fetched_at FROM http_cache WHERE key = ?", (key,)).fetchone()
        return None if row is None else (row[0], datetime.fromisoformat(row[1]))

    def put(self, key: str, body: str, fetched_at: datetime) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO http_cache (key, body, fetched_at) VALUES (?, ?, ?)",
                (key, body, fetched_at.astimezone(UTC).isoformat()),
            )


def _parsed[T](host: str, body: str, parse: Callable[[str], T]) -> T:
    try:
        return parse(body)
    except ValueError as exc:  # json.JSONDecodeError
        raise SourceError(host, "invalid JSON") from exc


def _cache_key(url: str, params: dict | None) -> str:
    if not params:
        return url
    return f"{url}?{urlencode(sorted(params.items()), doseq=True)}"
