"""odds: API-Football prices, live state and 90-minute scores for Paper Betting.

Free plan only. Calls go through CachedHttp. Odds and live use a 60s TTL so a retry inside that
window does not spend the daily budget twice; the budget is charged from `before_request`, which
CachedHttp skips on a fresh cache hit. A refused budget returns None. An `errors` object in the
JSON body (plan limits, a spent quota) raises SourceError; `errors.requests` also exhausts the day.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from predict.find import Match, Team
from predict.http import FOREVER, CachedHttp, SourceError
from predict.names import Aliases
from predict.paper.budget import Budget
from predict.paper.strategy import MATCH_RESULT, TOTAL_1_5, TOTAL_2_5, Answer
from predict.second_opinion import BASE_URL, _Skip, find_fixture

ODDS_TTL = timedelta(seconds=60)
LIVE_TTL = timedelta(seconds=60)
RESULTS_TTL = timedelta(seconds=60)
MIN_INTERVAL = 6.0  # free plan: 10 requests a minute

_WINNER = {"Home": "home", "Draw": "draw", "Away": "away"}
_TOTALS = {
    "Over 1.5": (TOTAL_1_5, "over"),
    "Under 1.5": (TOTAL_1_5, "under"),
    "Over 2.5": (TOTAL_2_5, "over"),
    "Under 2.5": (TOTAL_2_5, "under"),
}


class _Refused(Exception):
    """The budget would not pay for the network call."""


@dataclass(frozen=True)
class Snapshot:
    fixture_id: int
    fetched_at: datetime  # when we fetched the body
    updated_at: datetime  # when the feed last refreshed the prices (Price Age is measured from this)
    prices: dict[int, dict[Answer, float]]  # bookmaker id -> answer -> decimal price


@dataclass(frozen=True)
class LiveState:
    fixture_id: int
    status: str
    minute: int | None
    home_goals: int
    away_goals: int
    red_card: bool
    prices: dict[Answer, float | None]  # None = the feed has the answer suspended


@dataclass(frozen=True)
class FinalScore:
    fixture_id: int
    status: str
    home90: int | None
    away90: int | None


class ApiFootball:
    def __init__(
        self,
        http: CachedHttp,
        api_key: str,
        aliases: Aliases,
        budget: Budget,
        now: Callable[[], datetime],
    ) -> None:
        self._http = http
        self._aliases = aliases
        self._budget = budget
        self._now = now
        self._headers = {"x-apisports-key": api_key}

    def fixture_ids(
        self, day: date, matches: Sequence[tuple[str, str, datetime]], priority: str
    ) -> dict[tuple[str, str, datetime], int]:
        """Canonical (home, away, kickoff) -> fixture id. Unmapped or ambiguous pairs are absent.

        One `fixtures?date=` call, cached for good. An empty dict is also what a refused budget returns.
        """
        fetched = self._fetch("fixtures", {"date": day.isoformat()}, priority, ttl=FOREVER, live=False)
        if fetched is None:
            return {}
        found: dict[tuple[str, str, datetime], int] = {}
        for home, away, kickoff in matches:
            try:
                found[(home, away, kickoff)] = find_fixture(
                    _as_match(home, away, kickoff), fetched.value, self._aliases
                )
            except _Skip:
                continue
        return found

    def prematch(self, fixture_id: int, priority: str) -> Snapshot | None:
        """1xBet, Pinnacle and every other bookmaker on `/odds`. None when the budget refuses."""
        fetched = self._fetch("odds", {"fixture": fixture_id}, priority, ttl=ODDS_TTL, live=True)
        if fetched is None:
            return None
        return _snapshot(fixture_id, fetched.value, fetched.fetched_at)

    def live(self) -> dict[int, LiveState] | None:
        """Every live match from `/odds/live` and `/fixtures?live=all` (priority "live"). None if the budget refuses."""
        calls = (("odds/live", None), ("fixtures", {"live": "all"}))
        pending = [
            endpoint
            for endpoint, params in calls
            if not self._http.is_fresh(BASE_URL + endpoint, ttl=LIVE_TTL, params=params, live=True)
        ]
        if pending and not self._budget.can_spend("live", len(pending)):
            return None
        odds = self._fetch("odds/live", None, "live", ttl=LIVE_TTL, live=True)
        fixtures = self._fetch("fixtures", {"live": "all"}, "live", ttl=LIVE_TTL, live=True)
        if odds is None or fixtures is None:
            return None
        return _live_states(odds.value, fixtures.value)

    def results(self, day: date) -> dict[int, FinalScore] | None:
        """90-minute scores from `fixtures?date=` (priority "results"). None when the budget refuses.

        Shares the day's fixtures response with `fixture_ids`. This call's TTL is short, so a later
        settle pass refetches once the earlier snapshot is older than a minute.
        """
        fetched = self._fetch("fixtures", {"date": day.isoformat()}, "results", ttl=RESULTS_TTL, live=True)
        if fetched is None:
            return None
        scores: dict[int, FinalScore] = {}
        for item in fetched.value.get("response") or []:
            fulltime = (item.get("score") or {}).get("fulltime") or {}
            fid = int(item["fixture"]["id"])
            scores[fid] = FinalScore(
                fid, item["fixture"]["status"]["short"], fulltime.get("home"), fulltime.get("away")
            )
        return scores

    def _fetch(self, endpoint: str, params: dict | None, priority: str, *, ttl: timedelta, live: bool):
        def before() -> None:
            if not self._budget.try_spend(priority, endpoint):
                raise _Refused()

        try:
            return self._http.fetch_json(
                BASE_URL + endpoint,
                ttl=ttl,
                params=params,
                headers=self._headers,
                min_interval=MIN_INTERVAL,
                live=live,
                check=self._check,
                before_request=before,
            )
        except _Refused:
            return None

    def _check(self, body: Any) -> None:
        errors = body.get("errors") if isinstance(body, dict) else "not a JSON object"
        if not errors:
            return
        if isinstance(errors, dict) and "requests" in errors:
            self._budget.note_requests_error()
        detail = "; ".join(f"{k}: {v}" for k, v in errors.items()) if isinstance(errors, dict) else str(errors)
        raise SourceError("api-football", "API error: " + detail)


def _as_match(home: str, away: str, kickoff: datetime) -> Match:
    return Match(
        competition="PL",
        home=Team(id=None, name=home, short_name=home),
        away=Team(id=None, name=away, short_name=away),
        kickoff=kickoff,
        status="scheduled",
    )


def _snapshot(fixture_id: int, body: dict[str, Any], fetched_at: datetime) -> Snapshot:
    response = body.get("response") or []
    if not response:
        return Snapshot(fixture_id, fetched_at, fetched_at, {})
    item = response[0]
    updated_at = datetime.fromisoformat(item["update"]).astimezone(UTC)
    prices: dict[int, dict[Answer, float]] = {}
    for book in item.get("bookmakers") or []:
        quotes = _book_prices(book)
        if quotes:
            prices[int(book["id"])] = quotes
    return Snapshot(fixture_id, fetched_at, updated_at, prices)


def _live_states(odds_body: dict[str, Any], fixtures_body: dict[str, Any]) -> dict[int, LiveState]:
    states: dict[int, LiveState] = {}
    for item in fixtures_body.get("response") or []:
        fixture = item["fixture"]
        status = fixture.get("status") or {}
        goals = item.get("goals") or {}
        fid = int(fixture["id"])
        states[fid] = LiveState(
            fid,
            status.get("short") or status.get("long") or "",
            status.get("elapsed"),
            _goals(goals.get("home")),
            _goals(goals.get("away")),
            _red_card(item.get("events")),
            {},
        )
    for item in odds_body.get("response") or []:
        fixture = item["fixture"]
        fid = int(fixture["id"])
        prices = _live_prices(item.get("odds") or [])
        if fid in states:
            prev = states[fid]
            states[fid] = LiveState(
                fid, prev.status, prev.minute, prev.home_goals, prev.away_goals, prev.red_card, prices
            )
            continue
        status = fixture.get("status") or {}
        teams = item.get("teams") or {}
        states[fid] = LiveState(
            fid,
            status.get("long") or "",
            status.get("elapsed"),
            _goals((teams.get("home") or {}).get("goals")),
            _goals((teams.get("away") or {}).get("goals")),
            False,
            prices,
        )
    return states


def _goals(value: Any) -> int:
    return 0 if value is None else int(value)


def _red_card(events: Any) -> bool:
    return any(event.get("type") == "Card" and event.get("detail") == "Red Card" for event in events or [])


def _live_prices(markets: list[dict[str, Any]]) -> dict[Answer, float | None]:
    prices: dict[Answer, float | None] = {}
    for market in markets:
        name = market.get("name")
        for value in market.get("values") or []:
            answer = _live_answer(name, value)
            if answer is None:
                continue
            prices[answer] = None if value.get("suspended") else float(value["odd"])
    return prices


def _live_answer(name: str | None, value: dict[str, Any]) -> Answer | None:
    if name == "Fulltime Result" and value.get("value") in _WINNER:
        return (MATCH_RESULT, _WINNER[value["value"]])
    if name != "Match Goals":
        return None
    side = str(value.get("value") or "").lower()
    line = str(value.get("handicap"))
    if side not in {"over", "under"} or line not in {"1.5", "2.5"}:
        return None
    return (TOTAL_1_5 if line == "1.5" else TOTAL_2_5, side)


def _book_prices(book: dict[str, Any]) -> dict[Answer, float]:
    quotes: dict[Answer, float] = {}
    for bet in book.get("bets") or []:
        name = bet.get("name")
        for value in bet.get("values") or []:
            if name == "Match Winner" and value.get("value") in _WINNER:
                quotes[(MATCH_RESULT, _WINNER[value["value"]])] = float(value["odd"])
            elif name == "Goals Over/Under" and value.get("value") in _TOTALS:
                quotes[_TOTALS[value["value"]]] = float(value["odd"])
    return quotes
