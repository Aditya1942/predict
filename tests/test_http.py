from datetime import UTC, datetime, timedelta

import httpx
import pytest

from predict.http import FOREVER, CachedHttp, Fetched, SourceError

T0 = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
TTL = timedelta(hours=1)
URL = "https://a.test/x"


class FakeClock:
    def __init__(self) -> None:
        self.t = T0

    def __call__(self) -> datetime:
        return self.t

    def advance(self, **kwargs) -> None:
        self.t += timedelta(**kwargs)


class Harness:
    """A CachedHttp over a MockTransport; `status`/`body`/`down` set what the next request gets."""

    def __init__(self, db_path, *, status: int = 200, body: str = '{"ok": true}', fresh: bool = False) -> None:
        self.db_path = db_path
        self.requests: list[httpx.Request] = []
        self.sleeps: list[float] = []
        self.status = status
        self.body = body
        self.down = False
        self.clock = FakeClock()
        self.http = self.reopen(fresh=fresh)

    def reopen(self, *, fresh: bool = False) -> CachedHttp:
        client = httpx.Client(transport=httpx.MockTransport(self._handle))
        return CachedHttp(client, db_path=self.db_path, now=self.clock, sleep=self.sleeps.append, fresh=fresh)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.down:
            raise httpx.ConnectError("no route", request=request)
        return httpx.Response(self.status, text=self.body)


@pytest.fixture
def h(tmp_path):
    return Harness(tmp_path / "cache" / "http.db")


# --- TTL ---


def test_cache_hit_within_ttl_makes_no_request(h):
    assert h.http.get_text(URL, ttl=TTL) == '{"ok": true}'
    h.clock.advance(minutes=59)
    assert h.http.get_text(URL, ttl=TTL) == '{"ok": true}'
    assert len(h.requests) == 1


def test_expired_entry_refetches(h):
    h.http.get_text(URL, ttl=TTL)
    h.clock.advance(hours=1)
    h.body = "second"
    assert h.http.get_text(URL, ttl=TTL) == "second"
    assert len(h.requests) == 2


def test_forever_never_expires(h):
    h.http.get_text(URL, ttl=FOREVER)
    h.clock.advance(days=3650)
    h.http.get_text(URL, ttl=FOREVER)
    assert len(h.requests) == 1


def test_ttl_is_per_call(h):
    h.http.get_text(URL, ttl=FOREVER)
    h.clock.advance(hours=2)
    h.http.get_text(URL, ttl=TTL)
    assert len(h.requests) == 2


def test_zero_ttl_always_refetches(h):
    h.http.get_text(URL, ttl=timedelta(0))
    h.http.get_text(URL, ttl=timedelta(0))
    assert len(h.requests) == 2


def test_cache_persists_in_the_db_file(h):
    h.http.get_text(URL, ttl=TTL)
    assert h.db_path.exists()
    assert h.reopen().get_text(URL, ttl=TTL) == '{"ok": true}'
    assert len(h.requests) == 1


# --- JSON and failures ---


def test_get_json_parses(h):
    assert h.http.get_json(URL, ttl=TTL) == {"ok": True}


def test_invalid_json_raises_and_is_not_cached(h):
    h.body = "<html>maintenance</html>"
    with pytest.raises(SourceError, match=r"^a\.test: invalid JSON$"):
        h.http.get_json(URL, ttl=TTL)
    h.body = '{"ok": true}'
    assert h.http.get_json(URL, ttl=TTL) == {"ok": True}
    assert len(h.requests) == 2


def test_non_2xx_raises_and_is_not_cached(h):
    h.status = 502
    with pytest.raises(SourceError, match=r"^a\.test: HTTP 502$") as e:
        h.http.get_text(URL, ttl=TTL)
    assert e.value.source == "a.test"
    h.status = 200
    h.http.get_text(URL, ttl=TTL)
    assert len(h.requests) == 2


def test_transport_failure_raises_source_error(h):
    h.down = True
    with pytest.raises(SourceError, match=r"a\.test: .*no route"):
        h.http.get_text(URL, ttl=TTL)


# --- cache key ---


def test_params_are_sent_and_sorted_into_the_key(h):
    h.http.get_text(URL, ttl=TTL, params={"b": "2", "a": "1"})
    h.http.get_text(URL, ttl=TTL, params={"a": "1", "b": "2"})
    assert len(h.requests) == 1
    assert h.requests[0].url.params["a"] == "1"
    h.http.get_text(URL, ttl=TTL, params={"a": "1", "b": "3"})
    assert len(h.requests) == 2


def test_headers_are_sent_but_not_part_of_the_key(h):
    h.http.get_text(URL, ttl=TTL, headers={"x-apisports-key": "SECRET1"})
    assert h.requests[0].headers["x-apisports-key"] == "SECRET1"
    h.http.get_text(URL, ttl=TTL, headers={"x-apisports-key": "SECRET2"})
    assert len(h.requests) == 1
    assert b"SECRET" not in h.db_path.read_bytes()


# --- --fresh ---


def test_fresh_bypasses_live_entries_only(h):
    h.http.get_text("https://a.test/live", ttl=TTL, live=True)
    h.http.get_text("https://a.test/csv", ttl=TTL)
    fresh = h.reopen(fresh=True)
    fresh.get_text("https://a.test/live", ttl=TTL, live=True)
    fresh.get_text("https://a.test/csv", ttl=TTL)
    assert [r.url.path for r in h.requests] == ["/live", "/csv", "/live"]


def test_fresh_result_is_cached_for_later_runs(h):
    fresh = h.reopen(fresh=True)
    h.body = "new"
    fresh.get_text(URL, ttl=TTL, live=True)
    assert h.reopen().get_text(URL, ttl=TTL, live=True) == "new"
    assert len(h.requests) == 1


# --- stale fallback ---


def test_fetch_reports_fresh_network_read(h):
    got = h.http.fetch_json(URL, ttl=TTL, stale_ok=True)
    assert got == Fetched(value={"ok": True}, fetched_at=T0, stale=False)


def test_fetch_reports_cache_hit_with_its_fetch_time(h):
    h.http.get_text(URL, ttl=TTL)
    h.clock.advance(minutes=10)
    assert h.http.fetch_text(URL, ttl=TTL) == Fetched(value='{"ok": true}', fetched_at=T0, stale=False)


def test_stale_fallback_serves_any_age_when_source_is_down(h):
    h.http.get_json(URL, ttl=TTL)
    h.clock.advance(days=400)
    h.down = True
    assert h.http.fetch_json(URL, ttl=TTL, stale_ok=True) == Fetched(value={"ok": True}, fetched_at=T0, stale=True)


@pytest.mark.parametrize("failure", ["down", "http_error", "bad_json"])
def test_stale_fallback_covers_every_failure(h, failure):
    h.http.get_json(URL, ttl=TTL)
    h.clock.advance(hours=2)
    if failure == "down":
        h.down = True
    elif failure == "http_error":
        h.status = 500
    else:
        h.body = "not json"
    assert h.http.fetch_json(URL, ttl=TTL, stale_ok=True).stale is True


def test_stale_fallback_with_cold_cache_raises(h):
    h.down = True
    with pytest.raises(SourceError):
        h.http.fetch_json(URL, ttl=TTL, stale_ok=True)


def test_without_stale_ok_expired_entry_and_down_source_raises(h):
    h.http.get_text(URL, ttl=TTL)
    h.clock.advance(hours=2)
    h.down = True
    with pytest.raises(SourceError):
        h.http.get_text(URL, ttl=TTL)


def test_fresh_still_falls_back_to_stale_when_down(h):
    h.http.get_text(URL, ttl=TTL, live=True)
    fresh = h.reopen(fresh=True)
    h.down = True
    assert fresh.fetch_text(URL, ttl=TTL, live=True, stale_ok=True).stale is True


# --- throttle ---


def test_min_interval_sleeps_between_real_requests_to_one_host(h):
    h.http.get_text("https://a.test/one", ttl=TTL, min_interval=6.5)
    assert h.sleeps == []
    h.clock.advance(seconds=2)
    h.http.get_text("https://a.test/two", ttl=TTL, min_interval=6.5)
    assert h.sleeps == [pytest.approx(4.5)]


def test_min_interval_is_per_host_and_skipped_on_cache_hits(h):
    h.http.get_text("https://a.test/one", ttl=TTL, min_interval=6.5)
    h.http.get_text("https://a.test/one", ttl=TTL, min_interval=6.5)
    h.http.get_text("https://b.test/one", ttl=TTL, min_interval=6.5)
    assert h.sleeps == []


# --- check ---


def _reject_errors(body):
    if body.get("errors"):
        raise SourceError("api", "API error")


def test_check_rejects_body_without_caching_it(h):
    h.body = '{"errors": {"requests": "limit reached"}}'
    with pytest.raises(SourceError, match="API error"):
        h.http.get_json(URL, ttl=FOREVER, check=_reject_errors)
    h.body = '{"errors": [], "ok": true}'
    assert h.http.get_json(URL, ttl=FOREVER, check=_reject_errors)["ok"] is True
    assert len(h.requests) == 2


def test_check_rejection_falls_back_to_stale(h):
    h.http.get_json(URL, ttl=TTL, check=_reject_errors)
    h.clock.advance(hours=2)
    h.body = '{"errors": {"requests": "limit reached"}}'
    assert h.http.fetch_json(URL, ttl=TTL, check=_reject_errors, stale_ok=True).stale is True
