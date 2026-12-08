import numpy as np
import polars as pl
import pytest

pytest.importorskip("lightgbm")
pytest.importorskip("optuna")

from kevfit import features, lgbm, state  # noqa: E402
from kevfit.runs import RunConfig, RunError  # noqa: E402
from tests.kevfit.synthetic import league  # noqa: E402

SEASONS = (2014, 2015, 2016, 2017, 2023, 2024, 2025)


@pytest.fixture(scope="module")
def history() -> pl.DataFrame:
    return league(seed=11, seasons=SEASONS).with_columns(
        pl.lit("PL").alias("league"), pl.col("match_id").str.replace("^X:", "PL:")
    )


@pytest.fixture
def kevfit_home(tmp_path, monkeypatch):
    monkeypatch.setenv("KEVFIT_HOME", str(tmp_path))
    return tmp_path


def _config(name: str = "lgbm-main", **options) -> RunConfig:
    options = {"trials": 2, "max_rounds": 40} | options
    return RunConfig(name, "lgbm", 0, options, f"hash-{name}-{sorted(options.items())}")


def _split(history: pl.DataFrame, season: int) -> pl.DataFrame:
    return history.filter(pl.col("season") == season)


def test_temperature_recovers_known_scale():
    rng = np.random.default_rng(0)
    z = rng.normal(0, 2, size=(20000, 3))
    p = np.exp(z / 2.0) / np.exp(z / 2.0).sum(axis=1, keepdims=True)
    y = np.array([rng.choice(3, p=row) for row in p])
    assert lgbm.fit_temperature(z, y) == pytest.approx(2.0, rel=0.05)
    zb = rng.normal(0, 2, 20000)
    yb = (rng.random(20000) < 1 / (1 + np.exp(-zb / 0.5))).astype(float)
    assert lgbm.fit_temperature(zb, yb) == pytest.approx(0.5, rel=0.05)


def test_matrix_is_league_code_then_state_fields(history):
    feats = features.build(history)
    x, columns = lgbm.matrix(feats, state.MAIN)
    assert columns[0] == "league" and set(x[:, 0]) == {0.0}
    assert columns[1:] == [c for c in state.fields(feats).columns if c not in ("match_id", "league")]
    assert np.isnan(x).any()  # nulls stay native (NaN), no imputation
    _, no_market = lgbm.matrix(feats, state.VARIANTS["no-market"])
    assert not any(c.startswith("market_") for c in no_market)


def test_development_then_test_is_deterministic_and_never_refits(history, kevfit_home, tmp_path_factory, monkeypatch):
    config = _config()
    dev = lgbm.predictor(_split(history, 2024), history, "development", config)
    assert dev.height == _split(history, 2024).height
    total = dev["p_home"] + dev["p_draw"] + dev["p_away"]
    assert np.allclose(total.to_numpy(), 1.0)
    assert dev["p_over"].is_between(0, 1).all() and dev["home_xg"].is_finite().all()
    meta = (kevfit_home / "models" / "lgbm-main" / "meta.json").read_text()
    assert '"temperature"' in meta

    other = tmp_path_factory.mktemp("again")
    monkeypatch.setenv("KEVFIT_HOME", str(other))
    assert lgbm.predictor(_split(history, 2024), history, "development", config).equals(dev)

    monkeypatch.setattr(lgbm, "train_models", lambda *a: pytest.fail("test must not refit"))
    test = lgbm.predictor(_split(history, 2025), history, "test", config)
    assert test.height == _split(history, 2025).height


def test_loaded_models_predict_like_fitted_ones(history, kevfit_home):
    feats = features.build(history)
    config = _config()
    models = lgbm.train_models(feats, history, config)
    lgbm.save(models, kevfit_home / "m")
    loaded = lgbm.load(kevfit_home / "m", feats, history, config)
    part = feats.filter(pl.col("season") == 2025)
    assert lgbm.predict(models, part, state.MAIN).equals(lgbm.predict(loaded, part, state.MAIN))


def test_test_refuses_changed_config_or_missing_models(history, kevfit_home):
    with pytest.raises(RunError, match="kevfit run"):
        lgbm.predictor(_split(history, 2025), history, "test", _config())
    lgbm.predictor(_split(history, 2024), history, "development", _config())
    changed = RunConfig("lgbm-main", "lgbm", 0, {"trials": 2, "max_rounds": 40}, "other-hash")
    with pytest.raises(RunError, match="changed"):
        lgbm.predictor(_split(history, 2025), history, "test", changed)


def test_ablation_reuses_main_params(history, kevfit_home):
    with pytest.raises(RunError, match="params_from"):
        lgbm.predictor(
            _split(history, 2024),
            history,
            "development",
            _config("lgbm-no-market", market=False, params_from="lgbm-main"),
        )
    lgbm.predictor(_split(history, 2024), history, "development", _config())
    lgbm.predictor(
        _split(history, 2024), history, "development", _config("lgbm-no-market", market=False, params_from="lgbm-main")
    )
    import json

    main = json.loads((kevfit_home / "models" / "lgbm-main" / "meta.json").read_text())
    ablation = json.loads((kevfit_home / "models" / "lgbm-no-market" / "meta.json").read_text())
    assert ablation["params"] == main["params"] and ablation["variant"] == "no-market"
    assert not any(c.startswith("market_") for c in ablation["columns"])
