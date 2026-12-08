"""Kev + LightGBM ensemble (`kind = "ensemble"`): a linear pool p = w·Kev + (1 − w)·LightGBM of calibrated outputs.

One weight per question on the grid 0, 0.05, …, 1: `result` and `over_2_5` by development Log-Loss, xG (home and away
pooled, one weight) by development RMSE. Weights are chosen from the two Runs' development predictions and stored in
`<kevfit home>/models/<run>/meta.json`; test applies them to the two Runs' test predictions.
"""

import json
from typing import Any

import numpy as np
import polars as pl

from kevfit import paths
from kevfit.evaluate import outcomes
from kevfit.runs import RunConfig, RunError, RunStore
from kevfit.splits import Split

GRID = np.round(np.arange(0, 1.0001, 0.05), 2)
_RESULT = ("p_home", "p_draw", "p_away")
_RAW = ("raw_p_home", "raw_p_draw", "raw_p_away", "raw_p_over")


def _members(config: RunConfig) -> tuple[str, str]:
    kev, lgbm = config.options.get("kev"), config.options.get("lgbm")
    if not kev or not lgbm:
        raise RunError(f"experiments/{config.name}.toml needs `kev` and `lgbm` Run names")
    return str(kev), str(lgbm)


def _load(store: RunStore, name: str, split: Split) -> pl.DataFrame:
    p = store.predictions(name, split)
    if p is None:
        raise RunError(f"Run {name!r} has no {split} predictions yet")
    return p


def _pair(a: pl.DataFrame, b: pl.DataFrame) -> pl.DataFrame:
    cols = [*_RESULT, "p_over", *_RAW, "home_xg", "away_xg"]
    return a.select("match_id", *cols).join(b.select("match_id", *cols), on="match_id", suffix="_b")


def choose(pair: pl.DataFrame, matches: pl.DataFrame) -> dict[str, float]:
    actual = outcomes(matches).rename({"home_xg": "actual_home_xg", "away_xg": "actual_away_xg"})
    o = pair.join(actual, on="match_id")
    y = o["result"].to_numpy()
    pa, pb = o.select(_RESULT).to_numpy(), o.select([f"{c}_b" for c in _RESULT]).to_numpy()
    over = o["over"].to_numpy()
    oa, ob = o["p_over"].to_numpy(), o["p_over_b"].to_numpy()
    xa = np.concatenate([o["home_xg"].to_numpy(), o["away_xg"].to_numpy()])
    xb = np.concatenate([o["home_xg_b"].to_numpy(), o["away_xg_b"].to_numpy()])
    xy = np.concatenate([o["actual_home_xg"].to_numpy(), o["actual_away_xg"].to_numpy()]).astype(float)

    def result_ll(w: float) -> float:
        p = w * pa + (1 - w) * pb
        return float(-np.mean(np.log(np.clip(p[np.arange(len(y)), y], 1e-15, 1))))

    def over_ll(w: float) -> float:
        p = np.clip(w * oa + (1 - w) * ob, 1e-15, 1 - 1e-15)
        return float(-np.mean(over * np.log(p) + (1 - over) * np.log(1 - p)))

    def xg_rmse(w: float) -> float:
        keep = ~np.isnan(xy)
        return float(np.sqrt(np.mean((w * xa[keep] + (1 - w) * xb[keep] - xy[keep]) ** 2)))

    targets = (("result", result_ll), ("over_2_5", over_ll), ("xg", xg_rmse))
    return {name: float(min(GRID, key=f)) for name, f in targets}


def pool(pair: pl.DataFrame, w: dict[str, float]) -> pl.DataFrame:
    def mix(col: str, weight: float) -> pl.Expr:
        return (weight * pl.col(col) + (1 - weight) * pl.col(f"{col}_b")).alias(col)

    return pair.select(
        "match_id",
        *[mix(c, w["result"]) for c in (*_RESULT, *_RAW[:3])],
        mix("p_over", w["over_2_5"]),
        mix("raw_p_over", w["over_2_5"]),
        mix("home_xg", w["xg"]),
        mix("away_xg", w["xg"]),
    )


def predictor(matches: pl.DataFrame, history: pl.DataFrame, split: Split, config: RunConfig) -> pl.DataFrame:
    kev, lgbm = _members(config)
    store = RunStore(paths.home() / "runs")
    meta_path = paths.home() / "models" / config.name / "meta.json"
    pair = _pair(_load(store, kev, split), _load(store, lgbm, split))
    if split == "development":
        actual = history.select("match_id", "home_goals", "away_goals", "league", "home_xg", "away_xg")
        weights = choose(pair, actual)
        meta: dict[str, Any] = {
            "run": config.name,
            "config_hash": config.config_hash,
            "kev": kev,
            "lgbm": lgbm,
            "weights": weights,
        }
        meta_path.parent.mkdir(parents=True, exist_ok=True)
        meta_path.write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
    elif split == "test":
        if not meta_path.exists():
            raise RunError(f"run `kevfit run {config.name}` first (no stored weights)")
        meta = json.loads(meta_path.read_text())
        if meta["config_hash"] != config.config_hash:
            raise RunError(f"experiments/{config.name}.toml changed since its weights were chosen")
        weights = meta["weights"]
    else:
        raise RunError(f"ensemble Runs predict development or test, not {split}")
    out = pool(pair, weights)
    if out.height != matches.height:
        raise RunError(f"{kev} and {lgbm} share {out.height} of {matches.height} {split} Matches")
    return out
