"""goals: Strengths -> the three Markets + Projected Goals (spec §7). Pure: λ/μ, τ grid, in-play conditioning,
Market sums. One score grid feeds every Market (ADR 0001).

CONTRACT (other modules build against this; implement behind it):
"""

import math
from dataclasses import dataclass

import numpy as np

from predict.schema import (
    SCORELINE_CAP,
    Market,
    MatchResultMarket,
    OverUnderProbabilities,
    Prediction,
    ProjectedGoals,
    ResultProbabilities,
    Scorelines,
    SidePair,
    TotalGoalsMarket,
)
from predict.stats import Strengths

LINES = (1.5, 2.5)
FULL_TIME = 90


@dataclass(frozen=True)
class Nudge:
    """Team News multipliers on Projected Goals, already clamped by team_news."""

    home: float = 1.0
    away: float = 1.0


@dataclass(frozen=True)
class InPlay:
    minute: int
    home_goals: int
    away_goals: int


def price(strengths: Strengths, nudge: Nudge, in_play: InPlay | None) -> tuple[list[Market], ProjectedGoals]:
    """Markets in order: match_result, total_goals 1.5, total_goals 2.5.

    In play, the grid covers the remaining goals (λ, μ scaled by minutes_left/90, minutes_left = max(0, 90 − minute))
    shifted by the current score. ProjectedGoals stays the full-match λ/μ in play: it describes the teams, not the
    time left, so it is comparable across re-runs.

    Pick = highest probability; exact ties go to the earlier answer in declared order (home, draw, away; over, under).
    """
    lam = strengths.home.attack * strengths.away.defence * strengths.home_advantage
    mu = strengths.away.attack * strengths.home.defence
    final_lam, final_mu = lam * nudge.home, mu * nudge.away
    projected = ProjectedGoals(
        stats=SidePair(home=lam, away=mu),
        final=SidePair(home=final_lam, away=final_mu),
        team_news_multiplier=SidePair(home=nudge.home, away=nudge.away),
    )

    scored_home = scored_away = 0
    if in_play is not None:
        left = max(0, FULL_TIME - in_play.minute) / FULL_TIME
        final_lam, final_mu = final_lam * left, final_mu * left
        scored_home, scored_away = in_play.home_goals, in_play.away_goals

    grid = score_grid(final_lam, final_mu, strengths.rho)
    n = grid.shape[0]
    home_goals = np.arange(n)[:, None] + scored_home
    away_goals = np.arange(n)[None, :] + scored_away
    diff, total = home_goals - away_goals, home_goals + away_goals

    result = ResultProbabilities(
        home=_prob(grid[diff > 0].sum()), draw=_prob(grid[diff == 0].sum()), away=_prob(grid[diff < 0].sum())
    )
    markets: list[Market] = [
        MatchResultMarket(market="match_result", probabilities=result, pick=_pick(result, ("home", "draw", "away")))
    ]
    for line in LINES:
        under = _prob(grid[total < line].sum())  # settled lines give exactly 0 / 1
        ou = OverUnderProbabilities(over=_prob(1.0 - under), under=under)
        markets.append(
            TotalGoalsMarket(market="total_goals", line=line, probabilities=ou, pick=_pick(ou, ("over", "under")))
        )
    return markets, projected


def scorelines(final: SidePair, rho: float, in_play: InPlay | None) -> Scorelines:
    """Scoreline Probabilities of the final score from the final Projected Goals; capped at 0..5 per side plus a
    "6+" bucket. In play, like `price`: the remaining-goals grid shifted by the current score."""
    lam, mu = final.home, final.away
    scored_home = scored_away = 0
    if in_play is not None:
        left = max(0, FULL_TIME - in_play.minute) / FULL_TIME
        lam, mu = lam * left, mu * left
        scored_home, scored_away = in_play.home_goals, in_play.away_goals
    grid = score_grid(lam, mu, rho)
    n, top = grid.shape[0], SCORELINE_CAP + 1
    rows = np.minimum(np.arange(n) + scored_home, top)
    cols = np.minimum(np.arange(n) + scored_away, top)
    capped = np.zeros((top + 1, top + 1))
    np.add.at(capped, (rows[:, None], cols[None, :]), grid)
    return Scorelines(rho=rho, grid=[[_prob(p) for p in row] for row in capped])


def with_scorelines(doc: Prediction, rho: float) -> Prediction:
    """`doc` with `scorelines` filled in when missing (v1 documents); `rho` is the best ρ the reader has."""
    if doc.scorelines is not None:
        return doc
    m = doc.match
    in_play = (
        InPlay(minute=m.minute or 0, home_goals=m.score.home, away_goals=m.score.away)
        if m.status == "in_play" and m.score is not None
        else None
    )
    return doc.model_copy(update={"scorelines": scorelines(doc.projected_goals.final, rho, in_play)})


def score_grid(lam: float, mu: float, rho: float) -> np.ndarray:
    """`[i, j]` = P(home scores i, away scores j): Poisson(λ) × Poisson(μ), Dixon-Coles τ(ρ), truncated where the
    tail mass is negligible (< ~1e-15), renormalised to sum 1."""
    cap = _goal_cap(max(lam, mu))
    grid = np.outer(_poisson(lam, cap), _poisson(mu, cap))
    grid[0, 0] *= 1 - lam * mu * rho
    grid[0, 1] *= 1 + lam * rho
    grid[1, 0] *= 1 + mu * rho
    grid[1, 1] *= 1 - rho
    np.clip(grid, 0.0, None, out=grid)  # τ < 0 only for ρ outside the DC-valid range
    return grid / grid.sum()


def _goal_cap(rate: float) -> int:
    # mean + 12 sd + 12 leaves Poisson tail mass far below float precision for any realistic rate
    return max(2, math.ceil(rate + 12 * math.sqrt(rate) + 12))


def _poisson(rate: float, cap: int) -> np.ndarray:
    pmf = np.empty(cap + 1)
    pmf[0] = math.exp(-rate)
    for k in range(1, cap + 1):
        pmf[k] = pmf[k - 1] * rate / k
    return pmf


def _prob(p: float) -> float:
    """Clip float noise into [0, 1]."""
    return min(1.0, max(0.0, float(p)))


def _pick(probs, order: tuple[str, ...]):
    return max(order, key=lambda k: (getattr(probs, k), -order.index(k)))
