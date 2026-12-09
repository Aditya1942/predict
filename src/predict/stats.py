"""stats: Match -> Team Strength (spec §7). Hides football-data.co.uk + UEFA loaders, per-source name maps,
per-league time-decayed Dixon-Coles fits, the League Strength fit and the fit cache (~/.predict/cache/fits/).

CONTRACT (other modules build against this; implement behind it):
"""

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from predict.errors import Stop
from predict.find import Match
from predict.http import CachedHttp
from predict.names import Aliases
from predict.schema import Warning

XI = 0.0019  # time decay per day, untuned
WINDOW_SEASONS = 3


@dataclass(frozen=True)
class TeamStrength:
    attack: float  # effective α (League Strength shift already applied for Champions League Matches)
    defence: float  # effective β
    xg_for_last6: float | None  # key stats only
    xg_against_last6: float | None
    league_strength: float | None  # key stats only: this team's league net shift; None for league Matches


@dataclass(frozen=True)
class Strengths:
    """λ = home.attack · away.defence · home_advantage ; μ = away.attack · home.defence"""

    home: TeamStrength
    away: TeamStrength
    home_advantage: float  # γ; 1.0 at a neutral venue
    rho: float  # Dixon-Coles ρ
    data_as_of: dict[str, date]  # latest result date per league code used, and "uefa"
    warnings: tuple[Warning, ...] = ()  # e.g. stale fit because a source was down


class UnmappedTeam(Stop):
    """A stats-source team name that cannot be mapped; the message names the source and the name."""


class StatsUnavailable(Stop):
    """Cold fit cache while the source is down."""


def team_strengths(match: Match, as_of: datetime, *, http: CachedHttp, cache_dir: Path, aliases: Aliases) -> Strengths:
    raise NotImplementedError
