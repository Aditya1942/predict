"""A synthetic league for leakage tests: 6 teams, double round robin, two seasons, random stats and odds."""

from datetime import date, timedelta
from itertools import permutations

import numpy as np
import polars as pl

from kevfit.matches import SCHEMA

TEAMS = ("Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot")


def league(seed: int = 0, seasons: tuple[int, ...] = (2014, 2015)) -> pl.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for season in seasons:
        fixtures = list(permutations(TEAMS, 2))
        rng.shuffle(fixtures)
        day = date(season, 8, 1)
        # three fixtures share each date when possible (same-day games), no team twice on a day
        pending = list(fixtures)
        while pending:
            busy: set[str] = set()
            today = []
            for f in list(pending):
                if f[0] not in busy and f[1] not in busy and len(today) < 3:
                    today.append(f)
                    busy |= set(f)
                    pending.remove(f)
            for home, away in today:
                rows.append(_row(rng, season, day, home, away))
            day += timedelta(days=int(rng.integers(3, 9)))
    return pl.DataFrame(rows, schema=SCHEMA).sort("date", "home")


def _row(rng: np.random.Generator, season: int, day: date, home: str, away: str) -> dict:
    row = dict.fromkeys(SCHEMA)
    row.update(match_id=f"X:{season}:{home}:{away}", league="X", season=season, date=day, home=home, away=away)
    _randomise_result(rng, row)
    if rng.random() > 0.1:
        row.update(
            odds_home=float(rng.uniform(1.3, 6)),
            odds_draw=float(rng.uniform(2.8, 4.5)),
            odds_away=float(rng.uniform(1.3, 8)),
            odds_over_2_5=float(rng.uniform(1.4, 2.8)),
            odds_under_2_5=float(rng.uniform(1.4, 2.8)),
        )
    return row


RESULT_COLUMNS = tuple(
    [f"{s}_goals" for s in ("home", "away")]
    + [f"{s}_{m}" for s in ("home", "away") for m in ("xg", "npxg", "ppda_att", "ppda_def", "deep")]
)


def _randomise_result(rng: np.random.Generator, row: dict) -> None:
    for side in ("home", "away"):
        xg = float(rng.uniform(0.2, 3.0))
        row[f"{side}_goals"] = int(rng.poisson(xg))
        row[f"{side}_xg"] = xg
        row[f"{side}_npxg"] = xg if rng.random() > 0.2 else max(0.0, xg - 0.76)
        row[f"{side}_ppda_att"] = int(rng.integers(100, 400))
        row[f"{side}_ppda_def"] = int(rng.integers(8, 40))
        row[f"{side}_deep"] = int(rng.integers(0, 15))
    if rng.random() < 0.1:  # a Match without Understat data
        for c in RESULT_COLUMNS[2:]:
            row[c] = None


def perturb_from(matches: pl.DataFrame, cutoff: date, seed: int) -> pl.DataFrame:
    """Randomise every result/stat of Matches dated on or after `cutoff` (odds and fixtures stay)."""
    rng = np.random.default_rng(seed)
    rows = matches.to_dicts()
    for row in rows:
        if row["date"] >= cutoff:
            _randomise_result(rng, row)
    return pl.DataFrame(rows, schema=SCHEMA)
