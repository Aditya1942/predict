import math

import numpy as np
import pytest

from kevfit import metrics


def test_rps_by_hand():
    # forecast (0.5, 0.3, 0.2), home win: cumF = (0.5, 0.8), cumO = (1, 1) -> (0.25 + 0.04) / 2
    assert metrics.rps(np.array([[0.5, 0.3, 0.2]]), np.array([0]))[0] == pytest.approx(0.145)
    # away win: cumO = (0, 0) -> (0.25 + 0.64) / 2
    assert metrics.rps(np.array([[0.5, 0.3, 0.2]]), np.array([2]))[0] == pytest.approx(0.445)


def test_rps_penalises_draw_forecast_less_than_away_forecast_when_home_wins():
    draw_lean = metrics.rps(np.array([[0.3, 0.5, 0.2]]), np.array([0]))[0]
    away_lean = metrics.rps(np.array([[0.3, 0.2, 0.5]]), np.array([0]))[0]
    assert draw_lean < away_lean


def test_brier3_and_logloss3_by_hand():
    probs, outcome = np.array([[0.5, 0.3, 0.2]]), np.array([1])
    assert metrics.brier3(probs, outcome)[0] == pytest.approx(0.25 + 0.49 + 0.04)
    assert metrics.logloss3(probs, outcome)[0] == pytest.approx(-math.log(0.3))


def test_binary_metrics_by_hand():
    p, o = np.array([0.7, 0.7]), np.array([1.0, 0.0])
    assert metrics.brier2(p, o).tolist() == pytest.approx([0.09, 0.49])
    assert metrics.logloss2(p, o).tolist() == pytest.approx([-math.log(0.7), -math.log(0.3)])


def test_root_mean_is_rmse():
    assert metrics.root_mean(metrics.squared_error(np.array([1.0, 3.0]), np.array([0.0, 0.0]))) == pytest.approx(
        math.sqrt(5)
    )


def test_paired_bootstrap_is_deterministic_and_brackets_the_point():
    rng = np.random.default_rng(1)
    a, b = rng.random(300), rng.random(300) + 0.1
    first = metrics.paired_bootstrap(a, b)
    assert first == metrics.paired_bootstrap(a, b)
    assert first.low <= first.point <= first.high
    assert first.excludes_zero and first.high < 0


def test_paired_bootstrap_of_identical_losses_is_zero():
    a = np.linspace(0, 1, 50)
    d = metrics.paired_bootstrap(a, a.copy())
    assert (d.point, d.low, d.high) == (0.0, 0.0, 0.0) and not d.excludes_zero


def test_reliability_bins():
    p = np.array([0.05, 0.08, 0.95, 1.0])
    o = np.array([0.0, 1.0, 1.0, 1.0])
    assert metrics.reliability(p, o) == [
        (0.0, pytest.approx(0.065), 0.5, 2),
        (pytest.approx(0.9), pytest.approx(0.975), 1.0, 2),
    ]


def test_classwise_ece_hand_values():
    p = np.array([[0.75, 0.25], [0.75, 0.25], [0.15, 0.85], [0.15, 0.85]])
    y = np.array([0, 1, 1, 1])
    # class 0: bin 0.7 → pred .75 obs .5 (n 2); bin 0.1 → pred .15 obs 0 (n 2): (2/4)(.25) + (2/4)(.15) = .2
    # class 1: bin 0.2 → .25 vs .5; bin 0.8 → .85 vs 1: (2/4)(.25) + (2/4)(.15) = .2
    assert metrics.classwise_ece(p, y) == pytest.approx(0.2)
    assert metrics.classwise_ece(np.eye(2)[[0, 1]], np.array([0, 1])) == 0.0
