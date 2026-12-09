"""goals: Strengths -> the three Markets + Projected Goals (spec §7). Pure: λ/μ, τ grid, in-play conditioning,
Market sums. One score grid feeds every Market (ADR 0001).

CONTRACT (other modules build against this; implement behind it):
"""

from dataclasses import dataclass

from predict.schema import Market, ProjectedGoals
from predict.stats import Strengths

LINES = (1.5, 2.5)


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
    """Markets in order: match_result, total_goals 1.5, total_goals 2.5."""
    raise NotImplementedError
