import math
from datetime import date

import polars as pl
import pytest

from kevfit import pi
from kevfit.matches import SCHEMA


def test_update_by_hand():
    (hh, ha), (ah, aa) = pi.update((0.0, 0.0), (0.0, 0.0), 2, 0)
    psi = 3 * math.log10(1 + 2)
    assert hh == pytest.approx(psi * 0.035)
    assert ha == pytest.approx(psi * 0.035 * 0.7)
    assert aa == pytest.approx(-psi * 0.035)
    assert ah == pytest.approx(-psi * 0.035 * 0.7)


def test_expected_goal_difference_is_signed():
    assert pi.expected_goal_difference(3.0) == pytest.approx(9.0)
    assert pi.expected_goal_difference(-3.0) == pytest.approx(-9.0)
    assert pi.expected_goal_difference(0.0) == 0.0


def test_better_than_expected_raises_rating():
    (hh, _), _ = pi.update((1.0, 0.5), (0.2, 0.1), 1, 1)
    # expected ≈ 1.15 − 0.08 > 0 but a draw happened -> home rating falls
    assert hh < 1.0


def _m(d, season, home, away, hg, ag):
    r = dict.fromkeys(SCHEMA)
    r.update(
        match_id=f"{d}:{home}:{away}",
        league="X",
        season=season,
        date=d,
        home=home,
        away=away,
        home_goals=hg,
        away_goals=ag,
    )
    return r


def test_ratings_are_pre_match_and_promoted_team_takes_relegated_mean():
    rows = [
        _m(date(2014, 8, 1), 2014, "A", "B", 3, 0),
        _m(date(2014, 8, 1), 2014, "C", "D", 0, 0),  # same day: neither sees the other's update
        _m(date(2014, 8, 8), 2014, "B", "A", 0, 1),
        _m(date(2015, 8, 1), 2015, "A", "E", 1, 1),  # B, C, D left; E is promoted
    ]
    r = pi.ratings(pl.DataFrame(rows, schema=SCHEMA)).rows_by_key("match_id", named=True, unique=True)
    first = r["2014-08-01:A:B"]
    assert (first["home_pi_home"], first["away_pi_away"]) == (0.0, 0.0)
    a1, b1 = pi.update((0.0, 0.0), (0.0, 0.0), 3, 0)
    second = r["2014-08-08:B:A"]
    assert (second["home_pi_home"], second["home_pi_away"]) == pytest.approx(b1)
    b2, a2 = pi.update(b1, a1, 0, 1)
    third = r["2015-08-01:A:E"]
    assert (third["home_pi_home"], third["home_pi_away"]) == pytest.approx(a2)
    left = [b2, (0.0, 0.0), (0.0, 0.0)]  # B after two Matches; C and D drew 0-0 from equal ratings: unchanged
    expected = (sum(x[0] for x in left) / 3, sum(x[1] for x in left) / 3)
    assert (third["away_pi_home"], third["away_pi_away"]) == pytest.approx(expected)
