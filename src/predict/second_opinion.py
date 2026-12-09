"""second_opinion: API-Football `/predictions` shown beside ours, never blended (spec §9).

CONTRACT (other modules build against this; implement behind it):
"""

from dataclasses import dataclass
from datetime import datetime

from predict.find import Match
from predict.http import CachedHttp
from predict.names import Aliases
from predict.schema import SecondOpinion, Warning

BASE_URL = "https://v3.football.api-sports.io/"


@dataclass(frozen=True)
class SecondOpinionResult:
    opinion: SecondOpinion  # status "skipped" with empty markets when not available
    api_football_id: int | None
    warnings: tuple[Warning, ...] = ()


def second_opinion(
    match: Match, now: datetime, *, http: CachedHttp, api_key: str, aliases: Aliases
) -> SecondOpinionResult:
    """Never raises: every failure is status "skipped" + a warning."""
    raise NotImplementedError
