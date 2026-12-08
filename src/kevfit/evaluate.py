"""Scoring: per-Match losses of a Run's predictions against what happened, aggregates and paired differences."""

from dataclasses import dataclass

import numpy as np
import polars as pl

from kevfit import metrics

RESULT_INDEX = {"home": 0, "draw": 1, "away": 2}

# metric -> (question, aggregate). RMSE metrics aggregate as root of the mean squared error.
METRICS: dict[str, metrics.Aggregate] = {
    "result_rps": metrics.mean,
    "result_brier": metrics.mean,
    "result_logloss": metrics.mean,
    "over_brier": metrics.mean,
    "over_logloss": metrics.mean,
    "xg_rmse": metrics.root_mean,
    "xg_mae": metrics.mean,
    "home_xg_rmse": metrics.root_mean,
    "away_xg_rmse": metrics.root_mean,
    "home_xg_mae": metrics.mean,
    "away_xg_mae": metrics.mean,
}


def outcomes(matches: pl.DataFrame) -> pl.DataFrame:
    """match_id, league, result (0 home / 1 draw / 2 away), over (goals ≥ 3, 0/1), actual home/away xG."""
    return matches.select(
        "match_id",
        "league",
        pl.when(pl.col("home_goals") > pl.col("away_goals"))
        .then(0)
        .when(pl.col("home_goals") == pl.col("away_goals"))
        .then(1)
        .otherwise(2)
        .alias("result"),
        ((pl.col("home_goals") + pl.col("away_goals")) >= 3).cast(pl.Float64).alias("over"),
        "home_xg",
        "away_xg",
    )


@dataclass(frozen=True)
class Losses:
    """metric -> (match_ids, per-Match losses) over the Matches where that metric is defined for this Run."""

    by_metric: dict[str, tuple[np.ndarray, np.ndarray]]

    def value(self, metric: str) -> float | None:
        ids, losses = self.by_metric.get(metric, (None, None))
        return None if losses is None or len(losses) == 0 else METRICS[metric](losses)

    def n(self, metric: str) -> int:
        return len(self.by_metric[metric][0]) if metric in self.by_metric else 0

    def restricted(self, match_ids: set[str]) -> "Losses":
        out = {}
        for metric, (ids, losses) in self.by_metric.items():
            keep = np.fromiter((i in match_ids for i in ids), dtype=bool, count=len(ids))
            out[metric] = (ids[keep], losses[keep])
        return Losses(out)


def losses(predictions: pl.DataFrame, matches: pl.DataFrame) -> Losses:
    actual = outcomes(matches).rename({"home_xg": "actual_home_xg", "away_xg": "actual_away_xg"})
    df = predictions.join(actual.drop("league"), on="match_id", how="inner")
    out: dict[str, tuple[np.ndarray, np.ndarray]] = {}

    result = df.drop_nulls(["p_home", "p_draw", "p_away"])
    if result.height:
        probs = result.select("p_home", "p_draw", "p_away").to_numpy()
        outcome = result["result"].to_numpy()
        ids = result["match_id"].to_numpy()
        out["result_rps"] = (ids, metrics.rps(probs, outcome))
        out["result_brier"] = (ids, metrics.brier3(probs, outcome))
        out["result_logloss"] = (ids, metrics.logloss3(probs, outcome))

    over = df.drop_nulls(["p_over"])
    if over.height:
        p, o, ids = over["p_over"].to_numpy(), over["over"].to_numpy(), over["match_id"].to_numpy()
        out["over_brier"] = (ids, metrics.brier2(p, o))
        out["over_logloss"] = (ids, metrics.logloss2(p, o))

    xg = df.drop_nulls(["home_xg", "away_xg", "actual_home_xg", "actual_away_xg"])
    if xg.height:
        ids = xg["match_id"].to_numpy()
        sq_h = metrics.squared_error(xg["home_xg"].to_numpy(), xg["actual_home_xg"].to_numpy())
        sq_a = metrics.squared_error(xg["away_xg"].to_numpy(), xg["actual_away_xg"].to_numpy())
        ab_h = metrics.absolute_error(xg["home_xg"].to_numpy(), xg["actual_home_xg"].to_numpy())
        ab_a = metrics.absolute_error(xg["away_xg"].to_numpy(), xg["actual_away_xg"].to_numpy())
        out["xg_rmse"] = (ids, (sq_h + sq_a) / 2)  # root of the pooled mean over both sides
        out["xg_mae"] = (ids, (ab_h + ab_a) / 2)
        out["home_xg_rmse"], out["away_xg_rmse"] = (ids, sq_h), (ids, sq_a)
        out["home_xg_mae"], out["away_xg_mae"] = (ids, ab_h), (ids, ab_a)
    return Losses(out)


def compare(a: Losses, b: Losses, metric: str) -> metrics.Difference | None:
    """a − b on the Matches both score, paired bootstrap by Match."""
    if metric not in a.by_metric or metric not in b.by_metric:
        return None
    ids_a, la = a.by_metric[metric]
    ids_b, lb = b.by_metric[metric]
    index_b = {m: i for i, m in enumerate(ids_b)}
    pairs = [(i, index_b[m]) for i, m in enumerate(ids_a) if m in index_b]
    if not pairs:
        return None
    ia, ib = map(np.array, zip(*pairs, strict=True))
    return metrics.paired_bootstrap(la[ia], lb[ib], METRICS[metric])
