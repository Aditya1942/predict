"""second_opinion: API-Football `/predictions` shown beside ours, never blended (spec §9).

CONTRACT (other modules build against this; implement behind it):

Free plan only. On matchday (Free sees today-2 .. today) one `/fixtures?date=<kickoff date>` call finds the
API-Football fixture id by fuzzy-matching both teams (cached forever), then `/predictions?fixture=<id>` (6 h, live).
Match Result comes from `percent`; Total Goals gets only an over/under pick where `under_over` names or implies
the Line. Every failure (no key, not matchday, no confident id match, out of credits, HTTP/JSON errors) is
status "skipped" + one warning. An optional `budget` charges each real call to priority "t60" and is a no-op
when absent; a fresh cache hit is not charged again.
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, Protocol

from predict.find import Match, Team
from predict.goals import LINES
from predict.http import FOREVER, CachedHttp, SourceError
from predict.names import SOURCE_ACCEPT, SOURCE_LEAD, Aliases, normalize, score
from predict.schema import (
    ResultProbabilities,
    SecondOpinion,
    SecondOpinionMatchResult,
    SecondOpinionTotalGoals,
    Warning,
)

BASE_URL = "https://v3.football.api-sports.io/"

SOURCE = "second_opinion"
OPINION_TTL = timedelta(hours=6)
FREE_WINDOW_DAYS = 2  # Free plans see fixture dates from today-2 to today
KICKOFF_TOLERANCE = timedelta(hours=2)  # tie-break between equally named fixtures (e.g. senior vs U19)


@dataclass(frozen=True)
class SecondOpinionResult:
    opinion: SecondOpinion  # status "skipped" with empty markets when not available
    api_football_id: int | None
    warnings: tuple[Warning, ...] = ()


class _Skip(Exception):
    """Why the Second Opinion is skipped; the message becomes the warning."""


class _ApiBudget(Protocol):
    """The paper day's call budget. Absent means Second Opinion does not count its calls."""

    def try_spend(self, priority: str, endpoint: str, calls: int = 1) -> bool: ...

    def note_requests_error(self) -> None: ...


def second_opinion(
    match: Match,
    now: datetime,
    *,
    http: CachedHttp,
    api_key: str,
    aliases: Aliases,
    budget: _ApiBudget | None = None,
) -> SecondOpinionResult:
    """Never raises: every failure is status "skipped" + a warning."""
    fixture_id: int | None = None
    try:
        if not api_key:
            raise _Skip("no API-Football key (API_FOOTBALL_KEY)")
        kickoff_day = match.kickoff.astimezone(UTC).date()
        today = now.astimezone(UTC).date()
        if not timedelta(0) <= today - kickoff_day <= timedelta(days=FREE_WINDOW_DAYS):
            raise _Skip(f"API-Football Free only reaches matchday; kickoff is {kickoff_day.isoformat()}")
        headers = {"x-apisports-key": api_key}
        fixtures = _get(
            http, "fixtures", {"date": kickoff_day.isoformat()}, headers, ttl=FOREVER, live=False, budget=budget
        )
        fixture_id = find_fixture(match, fixtures, aliases)
        body = _get(http, "predictions", {"fixture": fixture_id}, headers, ttl=OPINION_TTL, live=True, budget=budget)
        opinion = _opinion(body)
    except _Skip as exc:
        return _skipped(str(exc), fixture_id)
    except SourceError as exc:
        return _skipped(f"API-Football failed: {exc}", fixture_id)
    except Exception as exc:  # malformed response shapes: never raise
        return _skipped(f"API-Football gave an unexpected response ({type(exc).__name__}: {exc})", fixture_id)
    return SecondOpinionResult(opinion=opinion, api_football_id=fixture_id)


def _skipped(message: str, fixture_id: int | None) -> SecondOpinionResult:
    opinion = SecondOpinion(source="api_football", status="skipped", markets=[], advice=None, raw=None)
    return SecondOpinionResult(
        opinion, fixture_id, (Warning(source=SOURCE, message=f"Second Opinion skipped: {message}"),)
    )


def _get(
    http: CachedHttp,
    endpoint: str,
    params: dict,
    headers: dict,
    *,
    ttl: timedelta,
    live: bool,
    budget: _ApiBudget | None = None,
) -> dict[str, Any]:
    """GET one endpoint; API-Football reports errors (credits, plan limits, bad key) in `errors` on HTTP 200.
    Such a body is rejected by `_check_errors`, so CachedHttp never caches it. `budget` is asked only when
    this call will hit the network."""

    def before_request() -> None:
        if budget is not None and not budget.try_spend("t60", endpoint):
            raise _Skip(f"API-Football {endpoint}: daily call budget refused")

    def check(body: Any) -> None:
        errors = body.get("errors") if isinstance(body, dict) else None
        if budget is not None and isinstance(errors, dict) and "requests" in errors:
            budget.note_requests_error()
        _check_errors(body)

    try:
        return http.get_json(
            BASE_URL + endpoint,
            ttl=ttl,
            params=params,
            headers=headers,
            live=live,
            check=check,
            before_request=before_request if budget is not None else None,
        )
    except SourceError as exc:
        if exc.detail.startswith(_API_ERROR):
            raise _Skip(f"API-Football {endpoint}: {exc.detail.removeprefix(_API_ERROR)}") from exc
        raise


_API_ERROR = "API error: "


def _check_errors(body: Any) -> None:
    errors = body.get("errors") if isinstance(body, dict) else "not a JSON object"
    if errors:
        detail = "; ".join(f"{k}: {v}" for k, v in errors.items()) if isinstance(errors, dict) else str(errors)
        raise SourceError("api-football", _API_ERROR + detail)


# --- fixture id ---


def find_fixture(match: Match, fixtures: dict[str, Any], aliases: Aliases) -> int:
    """The fixture whose home and away both clearly match ours: the best pair score (the weaker side's) must
    reach SOURCE_ACCEPT and lead the runner-up by SOURCE_LEAD; failing the lead, the one accepted candidate
    kicking off at our time wins."""
    overrides = aliases.source.get("api_football", {})
    scored: list[tuple[float, int, datetime]] = []
    for item in fixtures.get("response") or []:
        teams = item["teams"]
        pair = min(
            _side_score(teams["home"]["name"], match.home, overrides),
            _side_score(teams["away"]["name"], match.away, overrides),
        )
        scored.append((pair, int(item["fixture"]["id"]), datetime.fromisoformat(item["fixture"]["date"])))
    scored.sort(key=lambda s: -s[0])
    accepted = [s for s in scored if s[0] >= SOURCE_ACCEPT]
    if accepted:
        runner_up = scored[1][0] if len(scored) > 1 else 0.0
        if accepted[0][0] - runner_up >= SOURCE_LEAD:
            return accepted[0][1]
        on_time = [s for s in accepted if abs(s[2] - match.kickoff) <= KICKOFF_TOLERANCE]
        if len(on_time) == 1:
            return on_time[0][1]
    raise _Skip(f"no confident API-Football fixture for {match.home.name} v {match.away.name}")


def _side_score(api_name: str, team: Team, overrides: dict[str, str]) -> float:
    override = overrides.get(normalize(api_name))
    if override is not None:
        return 100.0 if normalize(override) == normalize(team.name) else 0.0
    return max(score(api_name, team.name), score(api_name, team.short_name))


# --- predictions ---


def _opinion(body: dict[str, Any]) -> SecondOpinion:
    response = body.get("response") or []
    if not response:
        raise _Skip("API-Football has no prediction for this fixture")
    predictions = response[0]["predictions"]
    percent = predictions["percent"]
    result = SecondOpinionMatchResult(
        market="match_result",
        probabilities=ResultProbabilities(**{side: _percent(percent[side]) for side in ("home", "draw", "away")}),
    )
    direction = _under_over(predictions.get("under_over"))
    totals = [
        SecondOpinionTotalGoals(market="total_goals", line=line, probabilities=None, pick=_pick(direction, line))
        for line in LINES
    ]
    return SecondOpinion(
        source="api_football", status="ok", markets=[result, *totals], advice=predictions.get("advice"), raw=predictions
    )


def _percent(text: str) -> float:
    """ "45%" -> 0.45"""
    return int(text.strip().rstrip("%")) / 100


_SIGNED = re.compile(r"([+-])\s*(\d+(?:\.\d+)?)")
_WORDED = re.compile(r"(over|under)\s*(\d+(?:\.\d+)?)", re.IGNORECASE)


def _under_over(text: Any) -> tuple[Literal["over", "under"], float] | None:
    """`under_over` as (direction, threshold): "+1.5" / "Over 1.5" -> ("over", 1.5); "-2.5" / "Under 2.5" ->
    ("under", 2.5). Anything else -> None."""
    if not isinstance(text, str):
        return None
    text = text.strip()
    if m := _SIGNED.fullmatch(text):
        return ("over" if m[1] == "+" else "under"), float(m[2])
    if m := _WORDED.fullmatch(text):
        return m[1].lower(), float(m[2])  # type: ignore[return-value]
    return None


def _pick(direction: tuple[Literal["over", "under"], float] | None, line: float) -> Literal["over", "under"] | None:
    """Over N implies Over every Line <= N; Under N implies Under every Line >= N."""
    if direction is None:
        return None
    side, threshold = direction
    if side == "over" and line <= threshold:
        return "over"
    if side == "under" and line >= threshold:
        return "under"
    return None
