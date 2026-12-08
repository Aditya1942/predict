import json

import numpy as np
import polars as pl
import pytest

from kevfit import ensemble, paths, report, runs
from tests.kevfit.synthetic import league

SEASONS = (2014, 2024, 2025)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("KEVFIT_HOME", str(tmp_path))
    history = league(seed=4, seasons=SEASONS).with_columns(
        pl.lit("PL").alias("league"), pl.col("match_id").str.replace("^X:", "PL:")
    )
    store = runs.RunStore(tmp_path / "runs")
    return history, store


def _member(history: pl.DataFrame, season: int, sharp: bool, tiers: bool = False) -> pl.DataFrame:
    """sharp: probabilities close to what happened, xG close to actual; otherwise flat."""
    part = history.filter(pl.col("season") == season)
    hg, ag = part["home_goals"].to_numpy(), part["away_goals"].to_numpy()
    y = np.where(hg > ag, 0, np.where(hg == ag, 1, 2))
    p = np.full((len(y), 3), 1 / 3)
    if sharp:
        p = np.full((len(y), 3), 0.1)
        p[np.arange(len(y)), y] = 0.8
    over = (hg + ag >= 3).astype(float)
    hx = part["home_xg"].fill_null(1.3).to_numpy()
    cols = {
        "match_id": part["match_id"],
        "p_home": p[:, 0],
        "p_draw": p[:, 1],
        "p_away": p[:, 2],
        "raw_p_home": p[:, 0],
        "raw_p_draw": p[:, 1],
        "raw_p_away": p[:, 2],
        "p_over": 0.2 + 0.6 * over if sharp else np.full(len(y), 0.5),
        "raw_p_over": 0.2 + 0.6 * over if sharp else np.full(len(y), 0.5),
        "home_xg": hx if sharp else np.full(len(y), 1.4),
        "away_xg": part["away_xg"].fill_null(1.1).to_numpy() if sharp else np.full(len(y), 1.2),
    }
    if tiers:
        t = np.full((len(y), 5), 0.2)
        for side in ("home", "away"):
            for k in range(5):
                cols[f"{side}_tier_{k}"] = t[:, k]
    return runs.frame(part, pl.DataFrame(cols))


def _config(name: str, kind: str, **options) -> runs.RunConfig:
    return runs.RunConfig(name, kind, 0, options, f"h-{name}")


def test_weights_follow_the_better_member_and_test_reuses_them(setup):
    history, store = setup
    kev, lgbm = _config("kev-football-v1", "kev"), _config("lgbm-main", "lgbm")
    store.create(kev, "s", _member(history, 2024, sharp=True, tiers=True))
    store.create(lgbm, "s", _member(history, 2024, sharp=False))
    config = _config("ens", "ensemble", kev="kev-football-v1", lgbm="lgbm-main")
    dev_part = history.filter(pl.col("season") == 2024)
    out = ensemble.predictor(dev_part, history, "development", config)
    assert out.height == dev_part.height
    w = json.loads((paths.home() / "models" / "ens" / "meta.json").read_text())["weights"]
    assert w["result"] == 1.0 and w["over_2_5"] == 1.0 and w["xg"] > 0.5

    test_part = history.filter(pl.col("season") == 2025)
    with pytest.raises(runs.RunError, match="no test predictions"):
        ensemble.predictor(test_part, history, "test", config)
    store.add_test(kev, "s", _member(history, 2025, sharp=False, tiers=True))
    store.add_test(lgbm, "s", _member(history, 2025, sharp=True))
    test = ensemble.predictor(test_part, history, "test", config)
    assert test["p_home"].to_list() == pytest.approx(store.predictions("kev-football-v1", "test")["p_home"].to_list())


def test_pool_is_linear():
    pair = pl.DataFrame(
        {
            c: [0.2]
            for c in (
                "p_home",
                "p_draw",
                "p_away",
                "p_over",
                "raw_p_home",
                "raw_p_draw",
                "raw_p_away",
                "raw_p_over",
                "home_xg",
                "away_xg",
            )
        }
    )
    pair = pair.with_columns(pl.lit(0.6).alias(f"{c}_b") for c in pair.columns).with_columns(
        pl.lit("m").alias("match_id")
    )
    out = ensemble.pool(pair, {"result": 0.25, "over_2_5": 0.5, "xg": 1.0})
    assert out["p_home"][0] == pytest.approx(0.25 * 0.2 + 0.75 * 0.6)
    assert out["p_over"][0] == pytest.approx(0.4)
    assert out["home_xg"][0] == pytest.approx(0.2)


def test_report_has_ablation_and_tier_sections(setup):
    history, store = setup
    store.create(_config("kev-football-v1", "kev"), "s", _member(history, 2024, sharp=True, tiers=True))
    store.create(_config("lgbm-main", "lgbm"), "s", _member(history, 2024, sharp=False))
    store.create(_config("lgbm-no-market", "lgbm", ablation_of="lgbm-main"), "s", _member(history, 2024, sharp=True))
    text = report.build(store, history, "s")
    assert "### Ablations" in text and "| `lgbm-no-market` | `lgbm-main` |" in text
    assert "### xG Tier ECE" in text and "`kev-football-v1` home xG Tiers" in text
    assert "MLX drift check: not run." in text
