"""LightGBM baseline: four models (`result` multiclass, `over_2_5` binary, `home_xg` / `away_xg` L2 regression on
Understat xG) on exactly the State fields (`state.fields`, same rounding), `league` categorical, nulls native.

- Fit on train (Matches with Understat xG, as the Kev records); Optuna TPE (seed = Run seed) picks params by
  development Log-Loss / RMSE with early stopping on development. An ablation Run (`params_from = "<run>"`) reuses
  that Run's tuned params and only early-stops.
- Temperature on raw logits, fit on calibration, for `result` and `over_2_5`; none for the regressors.
- Mac CPU, one thread, `deterministic = true`: the same snapshot + config gives identical models.

Models live in `<kevfit home>/models/<run name>/` (`meta.json` + one booster file per target). `kevfit run` fits
them; `kevfit predict --split test` loads them and refuses if the config or the train/calibration inputs changed.
"""

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
from scipy.optimize import minimize_scalar
from scipy.special import expit, log_softmax, softmax

from kevfit import features, paths, state
from kevfit.evaluate import outcomes
from kevfit.runs import RunConfig, RunError
from kevfit.splits import Split

TARGETS = ("result", "over_2_5", "home_xg", "away_xg")
_OBJECTIVE = {
    "result": {"objective": "multiclass", "num_class": 3, "metric": "multi_logloss"},
    "over_2_5": {"objective": "binary", "metric": "binary_logloss"},
    "home_xg": {"objective": "regression", "metric": "rmse"},
    "away_xg": {"objective": "regression", "metric": "rmse"},
}
_LABEL = {"result": "result", "over_2_5": "over", "home_xg": "home_xg", "away_xg": "away_xg"}
_LEAGUES = [c.value for c in paths.LEAGUES]
TRIALS = 50
MAX_ROUNDS = 2000
EARLY_STOP = 100


def models_dir(name: str) -> Path:
    return paths.home() / "models" / name


@dataclass(frozen=True)
class Data:
    x: np.ndarray
    y: dict[str, np.ndarray]
    ids: list[str]
    columns: list[str]


def _variant(config: RunConfig) -> state.Variant:
    """LightGBM never reads team names (the `names` ablation is Kev-only)."""
    v = state.variant_of(config.options)
    return state.Variant(market=v.market, dixon_coles=v.dixon_coles)


def matrix(feats: pl.DataFrame, variant: state.Variant) -> tuple[np.ndarray, list[str]]:
    """Feature matrix: `league` as a category code (column 0), then every State value; null -> NaN."""
    f = state.fields(feats, variant).drop("match_id")
    league = f["league"].replace_strict(_LEAGUES, list(range(len(_LEAGUES))), return_dtype=pl.Float64)
    values = f.drop("league").cast(pl.Float64)
    x = np.column_stack([league.to_numpy(), values.to_numpy()]) if values.width else league.to_numpy()[:, None]
    return np.asarray(x, dtype=np.float64), ["league", *values.columns]


def data(feats: pl.DataFrame, history: pl.DataFrame, split: Split, variant: state.Variant) -> Data:
    part = state.labelled(feats, history, split)
    x, columns = matrix(part, variant)
    o = outcomes(part.select("match_id", "league", "home_goals", "away_goals", "home_xg", "away_xg"))
    y = {t: o[_LABEL[t]].to_numpy().astype(np.float64) for t in TARGETS}
    return Data(x, y, part["match_id"].to_list(), columns)


def _base(target: str, seed: int) -> dict[str, Any]:
    return _OBJECTIVE[target] | {
        "seed": seed,
        "deterministic": True,
        "force_row_wise": True,
        "num_threads": 1,
        "verbosity": -1,
    }


def _dataset(d: Data, target: str, reference: Any = None) -> Any:
    import lightgbm as lgb

    return lgb.Dataset(
        d.x, d.y[target], feature_name=d.columns, categorical_feature=[0], reference=reference, free_raw_data=False
    )


def _fit(target: str, params: dict[str, Any], train: Data, dev: Data, max_rounds: int) -> Any:
    """Train on train, early-stop on development. Returns the booster cut at its best iteration."""
    import lightgbm as lgb

    dtrain = _dataset(train, target)
    ddev = _dataset(dev, target, dtrain)
    return lgb.train(
        params,
        dtrain,
        num_boost_round=max_rounds,
        valid_sets=[ddev],
        callbacks=[lgb.early_stopping(EARLY_STOP, verbose=False)],
    )


def tune(target: str, train: Data, dev: Data, seed: int, trials: int, max_rounds: int) -> dict[str, Any]:
    """Optuna TPE over num_leaves, learning_rate, min_data_in_leaf, feature_fraction, lambda_l2."""
    import optuna

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    metric = _OBJECTIVE[target]["metric"]

    def objective(trial: Any) -> float:
        params = _base(target, seed) | space(trial)
        booster = _fit(target, params, train, dev, max_rounds)
        return float(booster.best_score["valid_0"][metric])

    study = optuna.create_study(direction="minimize", sampler=optuna.samplers.TPESampler(seed=seed))
    study.optimize(objective, n_trials=trials)
    return dict(study.best_params)


def space(trial: Any) -> dict[str, Any]:
    return {
        "num_leaves": trial.suggest_int("num_leaves", 8, 128, log=True),
        "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.2, log=True),
        "min_data_in_leaf": trial.suggest_int("min_data_in_leaf", 20, 400, log=True),
        "feature_fraction": trial.suggest_float("feature_fraction", 0.5, 1.0),
        "lambda_l2": trial.suggest_float("lambda_l2", 1e-3, 10.0, log=True),
    }


def fit_temperature(logits: np.ndarray, y: np.ndarray) -> float:
    """T minimising Log-Loss of softmax(z / T) (multiclass, logits [n, k]) or sigmoid(z / T) (binary, [n])."""

    def nll(t: float) -> float:
        if logits.ndim == 1:
            z = logits / t
            return float(np.mean(np.logaddexp(0, z) - y * z))
        return float(-np.mean(log_softmax(logits / t, axis=1)[np.arange(len(y)), y.astype(int)]))

    return float(minimize_scalar(nll, bounds=(0.05, 20.0), method="bounded", options={"xatol": 1e-6}).x)


def _inputs_hash(*parts: Data) -> str:
    h = hashlib.sha256()
    for d in parts:
        h.update(np.ascontiguousarray(d.x).tobytes())
        for t in TARGETS:
            h.update(np.ascontiguousarray(d.y[t]).tobytes())
        h.update("\0".join(d.ids).encode())
    return h.hexdigest()[:16]


@dataclass
class Models:
    boosters: dict[str, Any]
    temperature: dict[str, float]
    meta: dict[str, Any]


def train_models(feats: pl.DataFrame, history: pl.DataFrame, config: RunConfig) -> Models:
    import lightgbm as lgb  # noqa: F401  (fail early if the extra is missing)

    variant = _variant(config)
    train, cal, dev = (data(feats, history, s, variant) for s in ("train", "calibration", "development"))
    for split, d in (("train", train), ("calibration", cal), ("development", dev)):
        if not d.ids:
            raise RunError(f"no {split} Matches with Understat xG: fetch the Understat seasons first")
    trials = int(config.options.get("trials", TRIALS))
    max_rounds = int(config.options.get("max_rounds", MAX_ROUNDS))
    source = config.options.get("params_from")
    if source:
        meta_path = models_dir(str(source)) / "meta.json"
        if not meta_path.exists():
            raise RunError(f"params_from = {source!r}: run `kevfit run {source}` first")
        tuned = json.loads(meta_path.read_text())["params"]
    else:
        tuned = {t: tune(t, train, dev, config.seed, trials, max_rounds) for t in TARGETS}
    boosters, temperature, iterations, dev_scores = {}, {}, {}, {}
    for t in TARGETS:
        booster = _fit(t, _base(t, config.seed) | tuned[t], train, dev, max_rounds)
        boosters[t] = booster
        iterations[t] = int(booster.best_iteration)
        dev_scores[t] = float(booster.best_score["valid_0"][_OBJECTIVE[t]["metric"]])
        if t in ("result", "over_2_5"):
            z = booster.predict(cal.x, raw_score=True, num_iteration=booster.best_iteration)
            temperature[t] = fit_temperature(np.asarray(z), cal.y[t])
    meta = {
        "run": config.name,
        "config_hash": config.config_hash,
        "feature_version": features.FEATURE_VERSION,
        "variant": variant.name,
        "columns": train.columns,
        "inputs_hash": _inputs_hash(train, cal),
        "params": tuned,
        "params_from": source,
        "best_iteration": iterations,
        "development_score": dev_scores,
        "temperature": temperature,
        "n": {"train": len(train.ids), "calibration": len(cal.ids), "development": len(dev.ids)},
    }
    return Models(boosters, temperature, meta)


def save(models: Models, where: Path) -> None:
    where.mkdir(parents=True, exist_ok=True)
    for t, b in models.boosters.items():
        b.save_model(str(where / f"{t}.txt"), num_iteration=b.best_iteration)
    (where / "meta.json").write_text(json.dumps(models.meta, indent=2, sort_keys=True) + "\n")


def load(where: Path, feats: pl.DataFrame, history: pl.DataFrame, config: RunConfig) -> Models:
    import lightgbm as lgb

    meta_path = where / "meta.json"
    if not meta_path.exists():
        raise RunError(f"no LightGBM models for {config.name!r} at {where}; run `kevfit run {config.name}` first")
    meta = json.loads(meta_path.read_text())
    if meta["config_hash"] != config.config_hash:
        raise RunError(f"experiments/{config.name}.toml changed since its models were fit")
    variant = _variant(config)
    now = _inputs_hash(data(feats, history, "train", variant), data(feats, history, "calibration", variant))
    if meta["inputs_hash"] != now:
        raise RunError(f"{config.name}: train/calibration inputs changed since the models were fit")
    boosters = {t: lgb.Booster(model_file=str(where / f"{t}.txt")) for t in TARGETS}
    return Models(boosters, meta["temperature"], meta)


def predict(models: Models, feats: pl.DataFrame, variant: state.Variant) -> pl.DataFrame:
    x, _ = matrix(feats, variant)

    def raw(t: str) -> np.ndarray:
        b = models.boosters[t]
        n = b.best_iteration if getattr(b, "best_iteration", 0) else None
        return np.asarray(b.predict(x, raw_score=True, num_iteration=n))

    z = raw("result")
    zo = raw("over_2_5")
    t_r, t_o = models.temperature["result"], models.temperature["over_2_5"]
    raw_p, p = softmax(z, axis=1), softmax(z / t_r, axis=1)

    return pl.DataFrame(
        {
            "match_id": feats["match_id"],
            "raw_p_home": raw_p[:, 0],
            "raw_p_draw": raw_p[:, 1],
            "raw_p_away": raw_p[:, 2],
            "p_home": p[:, 0],
            "p_draw": p[:, 1],
            "p_away": p[:, 2],
            "raw_p_over": expit(zo),
            "p_over": expit(zo / t_o),
            "home_xg": raw("home_xg"),  # regression: the raw score is the prediction
            "away_xg": raw("away_xg"),
        }
    )


def predictor(matches: pl.DataFrame, history: pl.DataFrame, split: Split, config: RunConfig) -> pl.DataFrame:
    """`kind = "lgbm"`. Development fits (and stores) the models; test loads them, never refits."""
    feats = features.build(history)
    where = models_dir(config.name)
    if split == "development":
        models = train_models(feats, history, config)
        save(models, where)
    elif split == "test":
        models = load(where, feats, history, config)
    else:
        raise RunError(f"LightGBM Runs predict development or test, not {split}")
    part = feats.filter(pl.col("match_id").is_in(matches["match_id"].implode()))
    out = predict(models, part, _variant(config))
    if not all(math.isfinite(v) for v in out["p_home"].to_list()):
        raise RunError("non-finite LightGBM probabilities")
    return out
