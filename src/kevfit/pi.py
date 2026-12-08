"""Pi-ratings (Constantinou & Fenton 2013) with fixed published parameters; walk-forward, per league.

Each team has a home rating and an away rating, in expected goal difference against an average league opponent.
A Match's features are the ratings before its date; all Matches of a date update together afterwards (a team
plays at most once per date, so the order within a date does not matter).

Season start: a team not in the league's previous season (promoted, or back after years away) starts at the mean
end-of-season ratings of the teams that left after that season. Every team starts at 0 in the league's first
season.
The season's team list counts as known at its start (it is: the fixture list is published before kickoff), so
"teams that left" uses the whole season's teams, not only those that have played so far.
"""

import math
from collections import defaultdict

import polars as pl

LAMBDA = 0.035  # learning rate
GAMMA = 0.7  # how much a home-rating change carries into the away rating, and vice versa
B = 10.0
C = 3.0

COLUMNS = ("home_pi_home", "home_pi_away", "away_pi_home", "away_pi_away")


def expected_goal_difference(rating: float) -> float:
    """A rating's expected goal difference: sign(R) · (b^{|R|/c} − 1)."""
    return math.copysign(B ** (abs(rating) / C) - 1, rating)


def update(
    home: tuple[float, float], away: tuple[float, float], home_goals: int, away_goals: int
) -> tuple[tuple[float, float], tuple[float, float]]:
    """(home team (home, away) ratings, away team (home, away) ratings) after one Match."""
    expected = expected_goal_difference(home[0]) - expected_goal_difference(away[1])
    observed = home_goals - away_goals
    error = abs(observed - expected)
    psi = C * math.log10(1 + error)
    psi_home = psi if expected < observed else -psi
    psi_away = -psi_home
    home_h = home[0] + psi_home * LAMBDA
    home_a = home[1] + (home_h - home[0]) * GAMMA
    away_a = away[1] + psi_away * LAMBDA
    away_h = away[0] + (away_a - away[1]) * GAMMA
    return (home_h, home_a), (away_h, away_a)


def ratings(matches: pl.DataFrame) -> pl.DataFrame:
    """match_id + each side's (home, away) Pi-ratings before the Match."""
    out: list[tuple] = []
    for _, league in matches.sort("date").group_by("league", maintain_order=True):
        out += _league(league)
    return pl.DataFrame(out, schema=["match_id", *COLUMNS], orient="row")


def _league(matches: pl.DataFrame) -> list[tuple]:
    state: dict[str, tuple[float, float]] = {}
    teams_by_season: dict[int, set[str]] = defaultdict(set)
    for r in matches.select("season", "home", "away").iter_rows():
        teams_by_season[r[0]] |= {r[1], r[2]}
    started: set[int] = set()
    out: list[tuple] = []
    for _, today in matches.group_by("date", maintain_order=True):
        for season in today["season"].unique().to_list():
            if season not in started:
                _start_season(state, teams_by_season, season)
                started.add(season)
        rows = today.select("match_id", "home", "away", "home_goals", "away_goals").iter_rows()
        updates = {}
        for match_id, home, away, hg, ag in rows:
            h, a = state[home], state[away]
            out.append((match_id, h[0], h[1], a[0], a[1]))
            new_h, new_a = update(h, a, hg, ag)
            updates[home], updates[away] = new_h, new_a
        state.update(updates)
    return out


def _start_season(state: dict, teams_by_season: dict[int, set[str]], season: int) -> None:
    previous = teams_by_season.get(season - 1)
    current = teams_by_season[season]
    if not previous:
        for team in current:
            state.setdefault(team, (0.0, 0.0))
        return
    left = [state[t] for t in sorted(previous - current) if t in state]
    start = (sum(r[0] for r in left) / len(left), sum(r[1] for r in left) / len(left)) if left else (0.0, 0.0)
    for team in current - previous:
        state[team] = start
