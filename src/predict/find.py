"""find: user text -> one Match (spec §6). Hides football-data.org v4, the team resolver + aliases, the Claude
fixture fallback, live score/minute, and refusing finished Matches.

CONTRACT (other modules build against this; implement behind it):
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date as Date
from datetime import datetime
from typing import Literal

from predict.claude import ClaudeRunner
from predict.errors import Stop
from predict.http import CachedHttp
from predict.names import Aliases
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


class NoMatchOnDate(Stop): ...


class AmbiguousTeam(Stop):
    def __init__(self, text: str, candidates: list[Team]) -> None:
        super().__init__(f"{text!r} could be: {', '.join(t.name for t in candidates)}")
        self.text = text
        self.candidates = candidates


class FinishedMatch(Stop): ...


class FixtureSourceDown(Stop):
    """football-data.org failed and the Claude fallback failed too."""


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
    raise NotImplementedError


def resolve_team(text: str, *, http: CachedHttp, token: str, aliases: Aliases, choose: Chooser | None = None) -> Team:
    """The same team lookup `find_match` uses ([user] alias -> fuzzy name/short name -> exact TLA), for
    `history --team`. Raises a Stop subclass."""
    raise NotImplementedError


def competition_teams(code: str, *, http: CachedHttp, token: str) -> list[Team]:
    """football-data.org team list for one Competition (7 d cache, any age as stale fallback). For other modules
    that need canonical names (stats mapping co.uk / UEFA names)."""
    raise NotImplementedError
