"""find: user text -> one Match (spec §6). Hides football-data.org v4, the team resolver + aliases, the Claude
fixture fallback, live score/minute, and refusing finished Matches.

CONTRACT (other modules build against this; implement behind it):
"""

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from datetime import date as Date
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, Field, ValidationError
from rapidfuzz import fuzz

from predict.claude import ClaudeFailed, ClaudeRunner
from predict.errors import Stop
from predict.http import CachedHttp, SourceError
from predict.names import SOURCE_ACCEPT, SOURCE_LEAD, Aliases, normalize, score
from predict.schema import Warning

# football-data.org code -> (schema `competition` slug, display name)
COMPETITIONS: dict[str, tuple[str, str]] = {
    "PL": ("premier_league", "Premier League"),
    "PD": ("la_liga", "La Liga"),
    "BL1": ("bundesliga", "Bundesliga"),
    "SA": ("serie_a", "Serie A"),
    "FL1": ("ligue_1", "Ligue 1"),
    "CL": ("champions_league", "Champions League"),
}
LOOKAHEAD_DAYS = 14


@dataclass(frozen=True)
class Team:
    id: int | None  # football-data.org team id; None only if a fallback name could not be tied to an id
    name: str  # canonical: the football-data.org full name, e.g. "Arsenal FC"
    short_name: str  # display only
    tla: str | None = None


@dataclass(frozen=True)
class Match:
    competition: str  # football-data.org code: a key of COMPETITIONS
    home: Team
    away: Team
    kickoff: datetime  # aware, UTC
    status: Literal["scheduled", "in_play"]
    score: tuple[int, int] | None = None  # (home, away) while in play
    minute: int | None = None
    stage: str | None = None  # football-data.org stage, e.g. "LEAGUE_STAGE", "FINAL"
    football_data_org_id: int | None = None  # None when found via the Claude fallback
    warnings: tuple[Warning, ...] = ()  # e.g. "Match found via web, not football-data.org"

    @property
    def neutral(self) -> bool:
        """The Champions League final is at a neutral venue (γ = 1)."""
        return self.stage == "FINAL"


class MatchNotFound(Stop): ...


class TeamNotFound(MatchNotFound):
    """No team matches the user's text."""


class NoMatchOnDate(Stop): ...


class AmbiguousTeam(Stop):
    def __init__(self, text: str, candidates: list[Team]) -> None:
        super().__init__(f"{text!r} could be: {', '.join(t.name for t in candidates)}")
        self.text = text
        self.candidates = candidates


class FinishedMatch(Stop): ...


class FixtureSourceDown(Stop):
    """football-data.org failed and the Claude fallback failed too."""


class UnmappedTeam(Stop):
    """The Claude fallback named a team that maps to no football-data.org team (fix: a [user] alias)."""


# Asked when a team name is ambiguous (the terminal prompt); None (e.g. under --json) raises AmbiguousTeam.
Chooser = Callable[[str, list[Team]], Team]


def find_match(
    text: str,
    now: datetime,
    date: Date | None = None,
    *,
    http: CachedHttp,
    claude: ClaudeRunner,
    token: str,
    aliases: Aliases,
    choose: Chooser | None = None,
) -> Match:
    """ "A v B" (v/vs/-/–/—) -> next Match between them; one team -> its next Match; within LOOKAHEAD_DAYS of `now`
    in the six Competitions. `date` picks the Match on that date. Raises a Stop subclass."""
    sides = parse_query(text)
    window = _Window.of(now, date)
    api = _Api(http, token)
    teams, failure = _load_teams(api)
    if failure is None:
        resolved: list[Team | None] = [_resolve(side, teams, aliases, choose) for side in sides]
        if len(resolved) == 2 and resolved[0] == resolved[1]:
            raise MatchNotFound(f"{text!r} names {resolved[0].name} twice")  # type: ignore[union-attr]
        try:
            return _from_football_data(api, [t for t in resolved if t is not None], window, claude)
        except SourceError as exc:
            failure = exc
    else:
        resolved = [_resolve_if_possible(side, teams, aliases, choose) for side in sides]
    return _web_fallback(text, resolved, window, teams, aliases, claude, failure)


def resolve_team(text: str, *, http: CachedHttp, token: str, aliases: Aliases, choose: Chooser | None = None) -> Team:
    """The same team lookup `find_match` uses ([user] alias -> fuzzy name/short name -> exact TLA), for
    `history --team`. Raises a Stop subclass."""
    teams, failure = _load_teams(_Api(http, token))
    try:
        return _resolve(text, teams, aliases, choose)
    except TeamNotFound as exc:
        if failure is not None:
            raise FixtureSourceDown(f"football-data.org team lists unavailable ({failure.detail}): {exc}") from exc
        raise


def competition_teams(code: str, *, http: CachedHttp, token: str) -> list[Team]:
    """football-data.org team list for one Competition (7 d cache, any age as stale fallback). For other modules
    that need canonical names (stats mapping co.uk / UEFA names)."""
    if code not in COMPETITIONS:
        raise ValueError(f"unknown Competition code {code!r}")
    try:
        return _Api(http, token).teams(code)
    except SourceError as exc:
        name = COMPETITIONS[code][1]
        raise FixtureSourceDown(f"football-data.org {name} team list unavailable: {exc.detail}") from exc


# ---------------------------------------------------------------------------------------------------------------
# football-data.org v4

BASE_URL = "https://api.football-data.org/v4"
SOURCE = "api.football-data.org"
MIN_INTERVAL = 6.5  # free tier: 10 requests/min
FIXTURES_TTL = timedelta(hours=1)  # live: --fresh bypasses it
TEAMS_TTL = timedelta(days=7)  # any age as stale fallback
LIVE_TTL = timedelta(0)  # score/minute: never read from the cache

_SCHEDULED = frozenset({"SCHEDULED", "TIMED"})
_IN_PLAY = frozenset({"IN_PLAY", "PAUSED", "LIVE", "EXTRA_TIME", "PENALTY_SHOOTOUT"})
_FINISHED = frozenset({"FINISHED", "AWARDED"})
_SKIPPED = frozenset({"POSTPONED", "SUSPENDED", "CANCELLED"})


class _Api:
    def __init__(self, http: CachedHttp, token: str) -> None:
        self._http = http
        self._token = token

    def teams(self, code: str, *, cache_only: bool = False) -> list[Team]:
        # cache_only: any cached body, whatever its age (used once the source has already failed this run)
        ttl = timedelta.max if cache_only else TEAMS_TTL
        payload = self._get(f"/competitions/{code}/teams", ttl=ttl, stale_ok=True)
        return _parsed(lambda: [_team(raw) for raw in payload["teams"]])

    def team_matches(self, team_id: int, day_from: Date, day_to: Date) -> list[dict]:
        params = {
            "competitions": ",".join(COMPETITIONS),
            "dateFrom": day_from.isoformat(),
            "dateTo": day_to.isoformat(),
        }
        payload = self._get(f"/teams/{team_id}/matches", ttl=FIXTURES_TTL, params=params, live=True)
        return _parsed(lambda: [m for m in payload["matches"] if isinstance(m, dict)])

    def match(self, match_id: int) -> dict:
        return self._get(f"/matches/{match_id}", ttl=LIVE_TTL)

    def _get(self, path: str, *, ttl: timedelta, params: dict | None = None, **opts: Any) -> dict:
        payload = self._http.fetch_json(
            BASE_URL + path,
            ttl=ttl,
            params=params,
            headers={"X-Auth-Token": self._token},
            min_interval=MIN_INTERVAL,
            **opts,
        ).value
        if not isinstance(payload, dict):
            raise SourceError(SOURCE, f"unexpected response: expected a JSON object, got {type(payload).__name__}")
        return payload


def _parsed[T](parse: Callable[[], T]) -> T:
    try:
        return parse()
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        raise SourceError(SOURCE, f"unexpected response: {exc!r}") from exc


def _team(raw: dict) -> Team:
    return Team(
        id=raw["id"],
        name=raw["name"],
        short_name=raw.get("shortName") or raw["name"],
        tla=(raw.get("tla") or "").strip() or None,
    )


def _kickoff(raw: dict) -> datetime:
    return datetime.fromisoformat(raw["utcDate"]).astimezone(UTC)


def _load_teams(api: _Api) -> tuple[list[Team], SourceError | None]:
    """Every team in the six Competitions, deduplicated by id. After the first failure the rest come from the cache
    only; the failure is returned alongside whatever teams could be read."""
    by_id: dict[int | None, Team] = {}
    failure: SourceError | None = None
    for code in COMPETITIONS:
        try:
            teams = api.teams(code, cache_only=failure is not None)
        except SourceError as exc:
            failure = failure or exc
            continue
        for team in teams:
            by_id.setdefault(team.id, team)
    return list(by_id.values()), failure


# ---------------------------------------------------------------------------------------------------------------
# user text -> Team (ported from v1 teams.py)

QUERY_SPLIT = re.compile(r"\s+(?:v\.?|vs\.?|-|–|—)\s+", re.IGNORECASE)
QUERY_ACCEPT = 85.0  # a clear match ...
QUERY_LEAD = 5.0  # ... that leads the runner-up by this much
QUERY_AMBIGUOUS = 70.0  # below a clear match but close enough to offer as candidates
QUERY_BAND = 10.0  # candidates within this many points of the top
SUGGESTIONS = 3


def parse_query(text: str) -> list[str]:
    """Split "A v B" / "A v. B" / "A vs B" / "A - B" (hyphen, en or em dash); one team gives [team]."""
    parts = [p.strip() for p in QUERY_SPLIT.split(text.strip(), maxsplit=1)]
    if not all(parts):
        raise MatchNotFound(f"cannot read {text!r}: expected a team or 'A v B'")
    return parts


def _name_fields(team: Team) -> tuple[str, ...]:
    return tuple(dict.fromkeys(f for f in (normalize(team.name), normalize(team.short_name)) if f))


def _query_score(query: str, team: Team) -> float:
    """Fuzzy over name and short name; the TLA only counts on an exact match (fuzzy TLA hits are false friends)."""
    if team.tla and query == normalize(team.tla):
        return 100.0
    return max((fuzz.WRatio(query, f) for f in _name_fields(team)), default=0.0)


def _resolve(text: str, teams: list[Team], aliases: Aliases, choose: Chooser | None) -> Team:
    by_name = {normalize(t.name): t for t in teams}
    aliased = list({t.id: t for n in aliases.user_alias(text) if (t := by_name.get(normalize(n)))}.values())
    if len(aliased) == 1:
        return aliased[0]
    if aliased:
        return _ambiguous(text, sorted(aliased, key=lambda t: t.name), choose)

    query = normalize(text)
    ranked = sorted(((_query_score(query, t), t) for t in teams), key=lambda st: (-st[0], st[1].name))
    top_score = ranked[0][0] if ranked else 0.0
    runner_up = ranked[1][0] if len(ranked) > 1 else 0.0
    if top_score >= QUERY_ACCEPT and top_score - runner_up >= QUERY_LEAD:
        return ranked[0][1]
    if top_score >= QUERY_AMBIGUOUS:
        return _ambiguous(text, [t for s, t in ranked if s >= top_score - QUERY_BAND], choose)
    closest = ", ".join(t.name for _, t in ranked[:SUGGESTIONS])
    raise TeamNotFound(f"no team matches {text!r}" + (f" (closest: {closest})" if closest else ""))


def _resolve_if_possible(text: str, teams: list[Team], aliases: Aliases, choose: Chooser | None) -> Team | None:
    """While football-data.org is down the team lists may be partial or empty: an unknown name is not a stop."""
    try:
        return _resolve(text, teams, aliases, choose)
    except TeamNotFound:
        return None


def _ambiguous(text: str, candidates: list[Team], choose: Chooser | None) -> Team:
    if choose is None:
        raise AmbiguousTeam(text, candidates)
    return choose(text, candidates)


# ---------------------------------------------------------------------------------------------------------------
# picking the Match

IN_PLAY_GRACE = timedelta(hours=3)  # a Match that kicked off this long ago may still be in play
HALF_TIME_MINUTES = 15


@dataclass(frozen=True)
class _Window:
    now: datetime
    earliest: datetime
    latest: datetime
    day: Date | None

    @classmethod
    def of(cls, now: datetime, day: Date | None) -> "_Window":
        now = now.astimezone(UTC)
        latest = now + timedelta(days=LOOKAHEAD_DAYS)
        earliest = min(datetime.combine(now.date(), time(), UTC), now - IN_PLAY_GRACE)
        if day is not None and not now.date() <= day <= latest.date():
            raise NoMatchOnDate(f"--date {day} is not within the next {LOOKAHEAD_DAYS} days")
        return cls(now, earliest, latest, day)

    def admits(self, kickoff: datetime) -> bool:
        if self.day is not None:
            return kickoff.date() == self.day and kickoff <= self.latest
        return self.earliest <= kickoff <= self.latest

    def describe(self) -> str:
        return f"on {self.day}" if self.day else f"in the next {LOOKAHEAD_DAYS} days"


def _from_football_data(api: _Api, teams: list[Team], window: _Window, claude: ClaudeRunner) -> Match:
    first, other = teams[0], teams[1] if len(teams) > 1 else None
    assert first.id is not None
    raws = api.team_matches(first.id, window.earliest.date(), window.latest.date())
    candidates = _parsed(lambda: sorted((r for r in raws if _is_candidate(r, other, window)), key=_kickoff))

    finished: dict | None = None
    for raw in candidates:
        if raw["status"] not in _FINISHED and _kickoff(raw) <= window.now:
            raw = api.match(raw["id"])  # the cached list may be an hour old: kicked off -> check fresh
        status = raw.get("status")
        if status in _FINISHED:
            finished = raw
        elif status not in _SKIPPED:
            return _parsed(lambda r=raw: _to_match(r, window.now, claude))

    if finished is not None:
        home, away = finished["homeTeam"]["name"], finished["awayTeam"]["name"]
        raise FinishedMatch(f"{home} v {away} ({_competition_name(finished)}) has finished")
    names = " v ".join(t.name for t in teams)
    if window.day is not None:
        raise NoMatchOnDate(f"no Match for {names} on {window.day}")
    raise MatchNotFound(f"no Match for {names} {window.describe()} in the six Competitions")


def _is_candidate(raw: dict, other: Team | None, window: _Window) -> bool:
    ids = (raw["homeTeam"].get("id"), raw["awayTeam"].get("id"))
    if None in ids:  # knockout opponent not decided yet
        return False
    if other is not None and other.id not in ids:
        return False
    return raw["competition"]["code"] in COMPETITIONS and raw["status"] not in _SKIPPED and window.admits(_kickoff(raw))


def _competition_name(raw: dict) -> str:
    return COMPETITIONS.get(raw["competition"]["code"], ("", raw["competition"]["code"]))[1]


def _to_match(raw: dict, now: datetime, claude: ClaudeRunner) -> Match:
    home, away, kickoff = _team(raw["homeTeam"]), _team(raw["awayTeam"]), _kickoff(raw)
    common = dict(
        competition=raw["competition"]["code"],
        home=home,
        away=away,
        kickoff=kickoff,
        stage=raw.get("stage"),
        football_data_org_id=raw["id"],
    )
    if raw["status"] not in _IN_PLAY:
        return Match(status="scheduled", **common)

    warnings: list[Warning] = []
    full_time = raw["score"]["fullTime"]
    if full_time["home"] is None or full_time["away"] is None:
        score = (0, 0)
        warnings.append(Warning(source="find", message="Live score missing from football-data.org; assuming 0-0"))
    else:
        score = (int(full_time["home"]), int(full_time["away"]))
    minute = _fdo_minute(raw.get("minute"))
    if minute is None and raw["status"] == "PAUSED":
        minute = 45  # half-time
    if minute is None:
        minute, warning = _web_minute(home, away, raw["competition"]["code"], kickoff, now, claude)
        warnings.append(warning)
    return Match(status="in_play", score=score, minute=minute, warnings=tuple(warnings), **common)


def _fdo_minute(value: Any) -> int | None:
    """football-data.org's `minute` (paid tiers; absent on the free tier), e.g. 52 or "45+2"."""
    if value is None:
        return None
    try:
        return int(str(value).split("+")[0])
    except ValueError:
        return None


# ---------------------------------------------------------------------------------------------------------------
# Claude web: the live minute and the fixture fallback

WEB_TOOLS = ("WebSearch", "WebFetch")
WEB_WARNING = "Match found via web, not football-data.org"
_URLS = {"type": "array", "items": {"type": "string"}, "minItems": 1, "description": "pages that show this"}


class _WebMinute(BaseModel):
    minute: int = Field(ge=0, le=130)
    urls: list[str] = Field(min_length=1)


_MINUTE_SCHEMA = {
    "type": "object",
    "properties": {"minute": {"type": "integer", "minimum": 0, "maximum": 130}, "urls": _URLS},
    "required": ["minute", "urls"],
    "additionalProperties": False,
}


def _web_minute(
    home: Team, away: Team, code: str, kickoff: datetime, now: datetime, claude: ClaudeRunner
) -> tuple[int, Warning]:
    prompt = (
        f"{home.name} v {away.name} ({COMPETITIONS[code][1]}) kicked off at {kickoff:%Y-%m-%d %H:%M} UTC and is "
        f"being played now ({now:%Y-%m-%d %H:%M} UTC). Search the web for a live score page and report the current "
        "match minute (count stoppage time as the half's last minute, e.g. 45+2 -> 45) with the URLs you used."
    )
    try:
        answer = _WebMinute.model_validate(claude.run(prompt, tools=WEB_TOOLS, output_schema=_MINUTE_SCHEMA).structured)
    except (ClaudeFailed, ValidationError):
        message = "Live minute unavailable from football-data.org and the web; estimated from kickoff time"
        return _estimated_minute(kickoff, now), Warning(source="find", message=message)
    return answer.minute, Warning(source="find", message="Live minute from web, not football-data.org")


def _estimated_minute(kickoff: datetime, now: datetime) -> int:
    elapsed = int((now - kickoff).total_seconds() // 60)
    if elapsed <= 45:
        return max(elapsed, 0)
    return min(max(elapsed - HALF_TIME_MINUTES, 45), 90)


class _WebMatch(BaseModel):
    found: bool
    competition: str | None = None
    home: str | None = None
    away: str | None = None
    kickoff_utc: AwareDatetime | None = None
    status: Literal["scheduled", "in_play", "finished"] | None = None
    score_home: int | None = Field(None, ge=0)
    score_away: int | None = Field(None, ge=0)
    minute: int | None = Field(None, ge=0, le=130)
    urls: list[str] = []


def _nullable(schema: dict) -> dict:
    return {"anyOf": [schema, {"type": "null"}]}


_FIXTURE_SCHEMA = {
    "type": "object",
    "properties": {
        "found": {"type": "boolean", "description": "false when no such Match could be found"},
        "competition": _nullable({"type": "string", "enum": list(COMPETITIONS)}),
        "home": _nullable({"type": "string"}),
        "away": _nullable({"type": "string"}),
        "kickoff_utc": _nullable({"type": "string", "description": "ISO 8601 with offset, e.g. 2026-12-09T20:00Z"}),
        "status": _nullable({"type": "string", "enum": ["scheduled", "in_play", "finished"]}),
        "score_home": _nullable({"type": "integer", "minimum": 0}),
        "score_away": _nullable({"type": "integer", "minimum": 0}),
        "minute": _nullable({"type": "integer", "minimum": 0, "maximum": 130}),
        "urls": _URLS,
    },
    "required": [
        "found",
        "competition",
        "home",
        "away",
        "kickoff_utc",
        "status",
        "score_home",
        "score_away",
        "minute",
        "urls",
    ],
    "additionalProperties": False,
}


def _fixture_prompt(text: str, resolved: list[Team | None], window: _Window) -> str:
    competitions = "; ".join(f"{code} = {name}" for code, (_, name) in COMPETITIONS.items())
    known = [t.name for t in resolved if t is not None]
    teams = f" The team(s) are: {', '.join(known)}." if known else ""
    when = (
        f"on {window.day}"
        if window.day
        else f"kicking off between {window.earliest:%Y-%m-%d %H:%M} and {window.latest:%Y-%m-%d %H:%M} UTC"
    )
    wanted = "the next Match between these two teams" if len(resolved) == 2 else "this team's next Match"
    return (
        f"Find {wanted}: {text!r}.{teams} Only these Competitions count: {competitions}. "
        f"It is now {window.now:%Y-%m-%d %H:%M} UTC; the Match must be {when} (or kicked off earlier today and still "
        "being played, or just finished). Search the web (official competition and club sites first) and report: "
        "the Competition code, the home and away team names as the competition's own site writes them, the kickoff "
        "time in UTC, the status (scheduled / in_play / finished), the score and match minute if it is being played "
        "or finished, and at least one URL that shows the fixture. If you cannot find such a Match, set found=false."
    )


def _web_fallback(
    text: str,
    resolved: list[Team | None],
    window: _Window,
    teams: list[Team],
    aliases: Aliases,
    claude: ClaudeRunner,
    failure: SourceError,
) -> Match:
    def down(detail: str) -> FixtureSourceDown:
        return FixtureSourceDown(f"football-data.org failed ({failure.detail}) and the web fallback {detail}")

    try:
        result = claude.run(_fixture_prompt(text, resolved, window), tools=WEB_TOOLS, output_schema=_FIXTURE_SCHEMA)
    except ClaudeFailed as exc:
        raise down(f"failed too: {exc}") from exc
    try:
        web = _WebMatch.model_validate(result.structured)
    except ValidationError as exc:
        raise down("returned something unusable") from exc
    if not web.found:
        raise down(f"found no Match for {text!r}")
    if web.competition not in COMPETITIONS or not (web.home and web.away and web.kickoff_utc and web.status):
        raise down("returned an incomplete Match")
    if not web.urls:
        raise down("gave no source URL")

    home, away = _map_web_name(web.home, teams, aliases), _map_web_name(web.away, teams, aliases)
    found = {_identity(home), _identity(away)}
    if any(t is not None and _identity(t) not in found for t in resolved):
        raise down(f"found {home.name} v {away.name}, not {text!r}")

    kickoff = web.kickoff_utc.astimezone(UTC)
    label = f"{home.name} v {away.name} ({COMPETITIONS[web.competition][1]})"
    if window.day is not None and kickoff.date() != window.day:
        raise NoMatchOnDate(f"{label} kicks off on {kickoff.date()}, not {window.day} (found via web)")
    if not window.admits(kickoff):
        raise MatchNotFound(f"{label} kicks off {kickoff:%Y-%m-%d}, not {window.describe()} (found via web)")
    if web.status == "finished":
        raise FinishedMatch(f"{label} has finished (found via web)")

    warnings = [Warning(source="find", message=WEB_WARNING)]
    score = minute = None
    if web.status == "in_play":
        score = (web.score_home or 0, web.score_away or 0)
        minute = web.minute
        if minute is None:
            minute = _estimated_minute(kickoff, window.now)
            warnings.append(Warning(source="find", message="Live minute estimated from kickoff time"))
    return Match(
        competition=web.competition,
        home=home,
        away=away,
        kickoff=kickoff,
        status=web.status,
        score=score,
        minute=minute,
        warnings=tuple(warnings),
    )


def _identity(team: Team) -> int | str:
    return team.id if team.id is not None else normalize(team.name)


def _map_web_name(name: str, teams: Iterable[Team], aliases: Aliases) -> Team:
    """A web team name -> a known team: exact name/short name, else a [user] alias, else a clear fuzzy match
    (source thresholds). An alias to a team missing from the cached lists keeps its canonical name without an id."""
    teams = list(teams)
    key = normalize(name)
    exact = {t.id: t for t in teams if key in _name_fields(t)}
    if len(exact) == 1:
        return next(iter(exact.values()))
    canonical = aliases.user_alias(name)
    if len(canonical) == 1:
        by_name = {normalize(t.name): t for t in teams}
        return by_name.get(normalize(canonical[0])) or Team(id=None, name=canonical[0], short_name=canonical[0])
    ranked = sorted(
        ((max(score(name, t.name), score(name, t.short_name)), t) for t in teams), key=lambda st: (-st[0], st[1].name)
    )
    if ranked:
        top_score, top = ranked[0]
        runner_up = ranked[1][0] if len(ranked) > 1 else 0.0
        if top_score >= SOURCE_ACCEPT and top_score - runner_up >= SOURCE_LEAD:
            return top
    raise UnmappedTeam(
        f"the web fallback named {name!r}, which matches no football-data.org team; add it to [user] in aliases.toml"
    )
