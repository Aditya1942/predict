from datetime import date

import polars as pl
import pytest

from kevfit import evaluate, report, runs
from kevfit.matches import SCHEMA
from kevfit.reference import PREDICTORS


def _matches() -> pl.DataFrame:
    """Train (2015) and development (2024) Matches: home win, draw, away win, 3+ goals, one without odds."""
    rows = []
    specs = [
        (2015, "A", "B", 2, 0, 1.8, 0.6, (2.0, 3.5, 4.0)),
        (2015, "B", "A", 1, 1, 1.0, 1.1, (2.5, 3.2, 3.0)),
        (2024, "A", "C", 0, 3, 0.7, 2.1, (1.8, 3.6, 4.5)),
        (2024, "C", "A", 2, 1, 1.5, 0.9, None),
    ]
    for i, (season, h, a, hg, ag, hx, ax, odds) in enumerate(specs):
        row = dict.fromkeys(SCHEMA)
        row.update(
            match_id=f"PL:{season}:{h}:{a}",
            league="PL",
            season=season,
            date=date(season, 8, 10 + i),
            home=h,
            away=a,
            home_goals=hg,
            away_goals=ag,
            home_xg=hx,
            away_xg=ax,
        )
        if odds:
            row.update(odds_home=odds[0], odds_draw=odds[1], odds_away=odds[2], odds_over_2_5=1.9, odds_under_2_5=1.9)
        rows.append(row)
    return pl.DataFrame(rows, schema=SCHEMA)


ALL = _matches()
DEV = ALL.filter(pl.col("season") == 2024)


def _config(tmp_path, name, kind, extra=""):
    path = tmp_path / f"{name}.toml"
    path.write_text(f'kind = "{kind}"\n{extra}')
    return runs.RunConfig.load(path)


def _predict(config, part=DEV, split="development"):
    return runs.frame(part, PREDICTORS[config.kind](part, ALL, split, config))


def test_uniform_and_climatology_use_train_only(tmp_path):
    uni = _predict(_config(tmp_path, "u", "uniform"))
    assert uni["p_home"].to_list() == pytest.approx([1 / 3, 1 / 3])
    assert uni["p_over"].to_list() == [0.5, 0.5]
    assert uni["home_xg"][0] == pytest.approx((1.8 + 0.6 + 1.0 + 1.1) / 4)
    clim = _predict(_config(tmp_path, "c", "climatology"))
    assert (clim["p_home"][0], clim["p_draw"][0], clim["p_away"][0]) == (0.5, 0.5, 0.0)
    assert clim["p_over"][0] == 0.0  # neither train Match had 3+ goals
    assert clim["home_xg"][0] == pytest.approx(1.4)


def test_market_devigs_and_leaves_missing_odds_null(tmp_path):
    m = _predict(_config(tmp_path, "m", "market"))
    total = 1 / 1.8 + 1 / 3.6 + 1 / 4.5
    assert m["p_home"][0] == pytest.approx((1 / 1.8) / total)
    assert m["p_over"][0] == pytest.approx(0.5)
    assert m["p_home"][1] is None and m["home_xg"][0] is None
    scored = evaluate.losses(m, ALL)
    assert scored.n("result_rps") == 1 and "xg_rmse" not in scored.by_metric


def test_run_store_refuses_reuse_and_second_test_and_changed_config(tmp_path):
    store = runs.RunStore(tmp_path / "runs")
    config = _config(tmp_path, "uniform", "uniform")
    store.create(config, "snap", _predict(config))
    with pytest.raises(runs.RunError, match="never reused"):
        store.create(config, "snap", _predict(config))
    with pytest.raises(runs.RunError, match="snapshot"):
        store.add_test(config, "other", _predict(config))
    store.add_test(config, "snap", _predict(config))
    with pytest.raises(runs.RunError, match="predicted once"):
        store.add_test(config, "snap", _predict(config))
    manifest = store.manifest("uniform")
    assert set(manifest["predicted_at"]) == {"development", "test"}
    assert {"git_sha", "git_dirty", "snapshot", "config_hash", "packages", "python"} <= set(manifest)
    changed = _config(tmp_path, "uniform", "uniform", "seed = 1\n")
    store2 = runs.RunStore(tmp_path / "runs2")
    store2.create(config, "snap", _predict(config))
    with pytest.raises(runs.RunError, match="changed"):
        store2.add_test(changed, "snap", _predict(changed))


def test_frame_requires_one_row_per_match(tmp_path):
    with pytest.raises(runs.RunError):
        runs.frame(DEV, pl.DataFrame({"match_id": ["PL:2024:A:C"]}))


def test_report_scores_runs_and_compares_with_baseline(tmp_path):
    store = runs.RunStore(tmp_path / "runs")
    for name, kind in (("uniform", "uniform"), ("market", "market"), ("lgbm-main", "climatology")):
        config = _config(tmp_path, name, kind)
        store.create(config, "snap", _predict(config))
    text = report.build(store, ALL, "snap")
    assert "Not decided" in text
    assert "## Development" in text and "No Run has predictions for this split yet." in text  # test
    assert "### Difference vs `lgbm-main`" in text
    assert "### Matches with market odds (n = 1)" in text
    assert "### Draw bias" in text and "### Reliability" in text
    # uniform RPS on the development Matches: away win (1/3,1/3,1/3) -> (1/9 + 4/9)/2; home win -> (4/9 + 1/9)/2
    assert f"| `uniform` | 2 | {5 / 18:.4f} |" in text


def test_xg_reference_rows_refuse_without_train_xg(tmp_path):
    no_xg = ALL.with_columns(
        pl.lit(None, dtype=pl.Float64).alias("home_xg"), pl.lit(None, dtype=pl.Float64).alias("away_xg")
    )
    config = _config(tmp_path, "u", "uniform")
    with pytest.raises(runs.RunError, match="Understat train seasons"):
        PREDICTORS["uniform"](DEV, no_xg, "development", config)
