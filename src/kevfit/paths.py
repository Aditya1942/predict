"""Where kevfit keeps its data. `KEVFIT_HOME` overrides the default `~/.predict/kevfit`."""

import os
from pathlib import Path

from predict.domain import LEAGUES, Competition

FIRST_SEASON = 2014  # warm-up season; the start year of a season names it (2014 = 2014/15)
LAST_SEASON = 2025  # test season; 2026/27 is in progress and excluded
SEASONS: tuple[int, ...] = tuple(range(FIRST_SEASON, LAST_SEASON + 1))


def home() -> Path:
    return Path(os.environ.get("KEVFIT_HOME") or Path.home() / ".predict" / "kevfit")


def raw_dir(root: Path | None = None) -> Path:
    return (root or home()) / "raw"


def understat_path(raw: Path, league: Competition, season: int) -> Path:
    return raw / "understat" / league.value / f"{season}.json"


def fdcouk_path(raw: Path, league: Competition, season: int) -> Path:
    return raw / "fdcouk" / league.value / f"{season}.csv"


__all__ = ["LEAGUES", "SEASONS", "fdcouk_path", "home", "raw_dir", "understat_path"]
