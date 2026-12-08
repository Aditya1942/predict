from datetime import date, timedelta

import numpy as np
import polars as pl
import pytest

from kevfit import dc
from kevfit.matches import SCHEMA
from tests.kevfit.synthetic import league


def test_probabilities_sum_to_one_and_favour_stronger_side():
    h, d, a, over = dc.probabilities(2.0, 0.8, -0.05)
    assert h + d + a == pytest.approx(1.0)
    assert h > a and 0 < over < 1


def test_rho_zero_is_independent_poisson():
    from scipy.stats import poisson

    _, d, _, _ = dc.probabilities(1.3, 1.1, 0.0)
    g = np.arange(dc.MAX_GOALS + 1)
    expected = float(np.sum(poisson.pmf(g, 1.3) * poisson.pmf(g, 1.1)))
    assert d == pytest.approx(expected / float(np.outer(poisson.pmf(g, 1.3), poisson.pmf(g, 1.1)).sum()))


def test_fit_recovers_strength_order():
    rng = np.random.default_rng(0)
    strength = {"A": 0.5, "B": 0.0, "C": -0.5}
    teams = {t: i for i, t in enumerate(strength)}
    rows = [(h, a) for h in strength for a in strength if h != a] * 60
    home = np.array([teams[h] for h, _ in rows])
    away = np.array([teams[a] for _, a in rows])
    hg = rng.poisson(np.exp(0.3 + 0.2 + np.array([strength[h] for h, _ in rows])))
    ag = rng.poisson(np.exp(0.3 + np.array([strength[a] for _, a in rows])))
    f, _ = dc.fit(home, away, hg.astype(float), ag.astype(float), np.ones(len(rows)), teams)
    assert f.att[0] > f.att[1] > f.att[2]
    assert f.home > 0


def test_first_dates_without_enough_history_are_null_and_later_ones_set():
    feats = dc.features(league())
    first_season = feats.head(10)
    assert first_season["dc_p_home"].null_count() == 10
    assert feats.tail(5)["dc_p_home"].null_count() == 0


def test_promoted_team_gets_relegated_mean_params():
    rng = np.random.default_rng(1)
    rows = []
    day = date(2014, 8, 1)
    teams14 = ["A", "B", "C", "D"]
    for _ in range(12):
        for h in teams14:
            for a in teams14:
                if h != a:
                    rows.append((day, 2014, h, a, int(rng.poisson(1.5)), int(rng.poisson(1.1))))
        day += timedelta(days=7)
    first_2015 = date(2015, 8, 1)
    rows.append((first_2015, 2015, "A", "E", 1, 0))  # D relegated, E promoted
    rows.append((first_2015, 2015, "B", "C", 1, 0))
    df = pl.DataFrame(
        [
            dict(
                dict.fromkeys(SCHEMA),
                match_id=f"{d}:{h}:{a}:{i}",
                league="X",
                season=s,
                date=d,
                home=h,
                away=a,
                home_goals=hg,
                away_goals=ag,
            )
            for i, (d, s, h, a, hg, ag) in enumerate(rows)
        ],
        schema=SCHEMA,
    )
    feats = dc.features(df)
    e_match = feats.filter(pl.col("match_id").str.contains(":A:E:"))
    # E plays as if it were D (the only relegated team), so A v E equals what A v D would give that day
    window = df.filter(pl.col("date") < first_2015)
    names = sorted(set(window["home"]) | set(window["away"]))
    teams = {t: i for i, t in enumerate(names)}
    w = np.exp(-dc.XI * np.array([(first_2015 - d).days for d in window["date"]], dtype=float))
    f, _ = dc.fit(
        np.array([teams[t] for t in window["home"]]),
        np.array([teams[t] for t in window["away"]]),
        window["home_goals"].to_numpy().astype(float),
        window["away_goals"].to_numpy().astype(float),
        w,
        teams,
    )
    d_idx = teams["D"]
    expected_la = float(np.exp(f.mu + f.att[d_idx] - f.defence[teams["A"]]))
    assert e_match["dc_lambda_away"][0] == pytest.approx(expected_la, rel=1e-3)
