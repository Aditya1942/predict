import math
from datetime import date

import numpy as np
import pytest

from predict.goals import InPlay, Nudge, price, score_grid
from predict.schema import MatchResultMarket, TotalGoalsMarket
from predict.stats import Strengths, TeamStrength


def _team(attack: float, defence: float) -> TeamStrength:
    return TeamStrength(attack=attack, defence=defence, xg_for_last6=None, xg_against_last6=None, league_strength=None)


def _strengths(home=(1.4, 0.9), away=(1.1, 1.0), home_advantage: float = 1.1, rho: float = -0.08) -> Strengths:
    return Strengths(
        home=_team(*home),
        away=_team(*away),
        home_advantage=home_advantage,
        rho=rho,
        data_as_of={"PL": date(2026, 12, 1)},
    )


CASES = [
    ((1.0, 1.0), 0.0),
    ((1.5, 1.1), -0.1),
    ((0.3, 3.2), -0.05),
    ((3.5, 0.2), 0.05),
    ((0.0, 0.0), -0.1),
    ((5.0, 4.5), -0.13),
]
NO_NUDGE = Nudge()
IN_PLAY = [None, InPlay(0, 0, 0), InPlay(30, 1, 0), InPlay(60, 0, 2), InPlay(89, 2, 2), InPlay(95, 1, 0)]


def _markets(strengths, nudge=NO_NUDGE, in_play=None):
    markets, projected = price(strengths, nudge, in_play)
    result, over15, over25 = markets
    assert isinstance(result, MatchResultMarket)
    assert isinstance(over15, TotalGoalsMarket) and over15.line == 1.5
    assert isinstance(over25, TotalGoalsMarket) and over25.line == 2.5
    return result, over15, over25, projected


@pytest.mark.parametrize(("rates", "rho"), CASES)
def test_grid_is_a_distribution(rates, rho):
    grid = score_grid(*rates, rho)
    assert grid.sum() == pytest.approx(1.0, abs=1e-12)
    assert (grid >= 0).all()


@pytest.mark.parametrize("rates", [r for r, _ in CASES])
def test_rho_zero_is_independent_poisson(rates):
    lam, mu = rates
    grid = score_grid(lam, mu, 0.0)
    for i in range(6):
        for j in range(6):
            expected = math.exp(-lam - mu) * lam**i * mu**j / (math.factorial(i) * math.factorial(j))
            assert grid[i, j] == pytest.approx(expected, abs=1e-12)


def test_known_small_case():
    # λ = 1·1·1, μ = 1·1, ρ = −0.1: τ(0,0)=1.1, τ(0,1)=τ(1,0)=0.9 → P(total ≤ 1) = 2.9·e⁻²
    result, over15, _, projected = _markets(_strengths(home=(1, 1), away=(1, 1), home_advantage=1, rho=-0.1))
    assert over15.probabilities.under == pytest.approx(2.9 * math.exp(-2), abs=1e-12)
    assert result.probabilities.home == pytest.approx(result.probabilities.away, abs=1e-12)
    assert projected.stats.home == 1 and projected.final.away == 1


@pytest.mark.parametrize("in_play", IN_PLAY)
@pytest.mark.parametrize(
    ("home", "away", "gamma", "rho"), [((1.4, 0.9), (1.1, 1.0), 1.1, -0.08), ((0.6, 1.4), (2, 0.7), 1, 0.0)]
)
def test_market_sums_are_consistent(home, away, gamma, rho, in_play):
    result, over15, over25, _ = _markets(_strengths(home, away, gamma, rho), Nudge(1.1, 0.9), in_play)
    p = result.probabilities
    assert p.home + p.draw + p.away == pytest.approx(1.0, abs=1e-12)
    for m in (over15, over25):
        assert m.probabilities.over + m.probabilities.under == pytest.approx(1.0, abs=1e-12)
    assert over15.probabilities.over >= over25.probabilities.over
    assert result.pick == max(("home", "draw", "away"), key=lambda k: getattr(p, k))


@pytest.mark.parametrize("in_play", [InPlay(10, 2, 0), InPlay(50, 1, 1), InPlay(80, 0, 2)])
def test_in_play_two_goals_scored_settles_over_15(in_play):
    _, over15, over25, _ = _markets(_strengths(), in_play=in_play)
    assert over15.probabilities.over == 1.0
    assert over15.probabilities.under == 0.0
    assert over15.pick == "over"
    assert 0 < over25.probabilities.over < 1


def test_in_play_full_time_settles_everything():
    result, over15, over25, _ = _markets(_strengths(), in_play=InPlay(90, 2, 1))
    assert (result.probabilities.home, result.probabilities.draw, result.probabilities.away) == (1.0, 0.0, 0.0)
    assert over15.probabilities.over == 1.0
    assert over25.probabilities.over == 1.0


def test_in_play_minute_zero_matches_pre_match():
    pre = _markets(_strengths())
    live = _markets(_strengths(), in_play=InPlay(0, 0, 0))
    assert pre[:3] == live[:3]


def test_in_play_lead_raises_win_prob():
    pre, *_ = _markets(_strengths())
    live, *_ = _markets(_strengths(), in_play=InPlay(60, 1, 0))
    assert live.probabilities.home > pre.probabilities.home


def test_nudge_raises_that_sides_win_prob():
    base, *_ = _markets(_strengths())
    home_up, *_ = _markets(_strengths(), Nudge(home=1.2))
    away_up, *_ = _markets(_strengths(), Nudge(away=1.2))
    assert home_up.probabilities.home > base.probabilities.home
    assert away_up.probabilities.away > base.probabilities.away


def test_projected_goals_pre_and_post_nudge():
    _, _, _, projected = _markets(_strengths(), Nudge(1.2, 0.9), InPlay(70, 1, 1))
    lam, mu = 1.4 * 1.0 * 1.1, 1.1 * 0.9
    assert projected.stats.home == pytest.approx(lam)
    assert projected.stats.away == pytest.approx(mu)
    assert projected.final.home == pytest.approx(lam * 1.2)
    assert projected.final.away == pytest.approx(mu * 0.9)
    assert (projected.team_news_multiplier.home, projected.team_news_multiplier.away) == (1.2, 0.9)


def test_probabilities_stay_in_unit_interval():
    grid = score_grid(8.0, 0.01, -0.2)
    assert np.all((grid >= 0) & (grid <= 1))


def _sum(grid) -> float:
    return sum(map(sum, grid))


@pytest.mark.parametrize("rates", [(1.4, 1.1), (0.3, 0.2), (3.5, 2.8)])
def test_scorelines_are_a_capped_distribution(rates):
    from predict.goals import scorelines
    from predict.schema import SidePair

    s = scorelines(SidePair(home=rates[0], away=rates[1]), -0.08, None)
    assert len(s.grid) == 7 and all(len(row) == 7 for row in s.grid)
    assert _sum(s.grid) == pytest.approx(1.0)
    full = score_grid(*rates, -0.08)
    assert s.grid[1][0] == pytest.approx(full[1, 0])
    assert s.grid[6][0] == pytest.approx(full[6:, 0].sum())


def test_scorelines_match_the_markets():
    from predict.goals import scorelines

    strengths = _strengths()
    markets, projected = price(strengths, NO_NUDGE, None)
    grid = np.array(scorelines(projected.final, strengths.rho, None).grid)
    i, j = np.indices(grid.shape)
    assert grid[i > j].sum() == pytest.approx(markets[0].probabilities.home, abs=1e-5)  # 6+ v 6+ is lumped
    assert grid[i + j < 3].sum() == pytest.approx(markets[2].probabilities.under)


def test_scorelines_in_play_count_the_current_score():
    from predict.goals import scorelines
    from predict.schema import SidePair

    s = scorelines(SidePair(home=1.5, away=1.0), 0.0, InPlay(minute=90, home_goals=2, away_goals=1))
    assert s.grid[2][1] == pytest.approx(1.0)
    s = scorelines(SidePair(home=1.5, away=1.0), 0.0, InPlay(minute=60, home_goals=7, away_goals=0))
    assert sum(s.grid[6]) == pytest.approx(1.0)
