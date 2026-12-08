"""League Matches with xG: Understat, or football-data.co.uk when Understat is down."""

from typing import Protocol

from predict.domain import Competition, MatchRecord
from predict.errors import SourceError
from predict.teams import Aliases

_COUK = "football_data_couk"


class LeagueMatches(Protocol):
    def league_matches(self, comp: Competition, season: int) -> list[MatchRecord]: ...


class UnderstatWithBackup:
    """Understat first; when it fails, football-data.co.uk with its team names turned into Understat's.

    Backup records carry `source="football-data.co.uk"`, so the ratings can say the Prediction used them.
    """

    def __init__(self, understat: LeagueMatches, couk: LeagueMatches, aliases: Aliases) -> None:
        self._understat = understat
        self._couk = couk
        self._aliases = aliases

    def league_matches(self, comp: Competition, season: int) -> list[MatchRecord]:
        try:
            return self._understat.league_matches(comp, season)
        except SourceError as down:
            try:
                records = self._couk.league_matches(comp, season)
            except SourceError as backup_down:
                raise SourceError(down.source, f"{down.detail}; backup {backup_down}") from backup_down
        return [
            r.model_copy(
                update={"home_name": self._understat_name(r.home_name), "away_name": self._understat_name(r.away_name)}
            )
            for r in records
        ]

    def _understat_name(self, couk_name: str) -> str:
        return self._aliases.source_override(_COUK, couk_name) or couk_name
