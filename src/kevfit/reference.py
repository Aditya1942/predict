"""Run predictors: model-free Reference Rows (uniform, climatology, market), Dixon-Coles, and the LightGBM kind."""

import polars as pl

from kevfit import dc, ensemble, kevmodel, lgbm
from kevfit.evaluate import outcomes
from kevfit.runs import Predictor, RunConfig, RunError
from kevfit.splits import Split, split_of
from predict.odds import devig


def _train(matches: pl.DataFrame) -> pl.DataFrame:
    return matches.filter(pl.col("season").map_elements(split_of, return_dtype=pl.String) == "train")


def _mean(values: pl.Series) -> float:
    values = values.drop_nulls()
    if values.is_empty():
        raise RunError("no train-season xG: fetch the Understat train seasons (2015/16–2022/23) first")
    return float(values.mean())


def _mean_xg(train: pl.DataFrame) -> float:
    return _mean(pl.concat([train["home_xg"], train["away_xg"]]))


def uniform(matches: pl.DataFrame, history: pl.DataFrame, split: Split, config: RunConfig) -> pl.DataFrame:
    xg = _mean_xg(_train(history))
    return _constant(matches, (1 / 3, 1 / 3, 1 / 3), 0.5, xg, xg)


def climatology(matches: pl.DataFrame, history: pl.DataFrame, split: Split, config: RunConfig) -> pl.DataFrame:
    train = outcomes(_train(history))
    n = train.height
    result = tuple(float((train["result"] == k).sum() / n) for k in range(3))
    over = float(train["over"].mean())
    return _constant(matches, result, over, _mean(train["home_xg"]), _mean(train["away_xg"]))


def market(matches: pl.DataFrame, history: pl.DataFrame, split: Split, config: RunConfig) -> pl.DataFrame:
    """Pre-match market-average odds, proportionally de-vigged. A Match without odds gets nulls (scored on the
    market subset only). The market has no xG."""
    rows = []
    for r in matches.iter_rows(named=True):
        result = over = None
        prices = (r["odds_home"], r["odds_draw"], r["odds_away"])
        if all(p is not None for p in prices):
            result = devig(dict(zip(("home", "draw", "away"), prices, strict=True)))
        if r["odds_over_2_5"] is not None and r["odds_under_2_5"] is not None:
            over = devig({"over": r["odds_over_2_5"], "under": r["odds_under_2_5"]})["over"]
        h, d, a = (result["home"], result["draw"], result["away"]) if result else (None, None, None)
        rows.append((r["match_id"], h, d, a, over))
    df = pl.DataFrame(rows, schema=["match_id", "p_home", "p_draw", "p_away", "p_over"], orient="row")
    return _with_raw(df)


def _constant(matches: pl.DataFrame, result: tuple, over: float, home_xg: float, away_xg: float) -> pl.DataFrame:
    df = matches.select("match_id").with_columns(
        pl.lit(result[0]).alias("p_home"),
        pl.lit(result[1]).alias("p_draw"),
        pl.lit(result[2]).alias("p_away"),
        pl.lit(over).alias("p_over"),
        pl.lit(home_xg).alias("home_xg"),
        pl.lit(away_xg).alias("away_xg"),
    )
    return _with_raw(df)


def _with_raw(df: pl.DataFrame) -> pl.DataFrame:
    """No calibration for these rows: raw = calibrated."""
    return df.with_columns(pl.col(c).alias(f"raw_{c}") for c in ("p_home", "p_draw", "p_away", "p_over"))


def dixon_coles(matches: pl.DataFrame, history: pl.DataFrame, split: Split, config: RunConfig) -> pl.DataFrame:
    """The feature pipeline's walk-forward DC probabilities, uncalibrated. λ stands in for xG ("goals-model
    proxy"). Fit on all Matches so the windows before the split's first dates are complete."""
    feats = dc.features(history).filter(pl.col("match_id").is_in(matches["match_id"].implode()))
    df = feats.select(
        "match_id",
        pl.col("dc_p_home").alias("p_home"),
        pl.col("dc_p_draw").alias("p_draw"),
        pl.col("dc_p_away").alias("p_away"),
        pl.col("dc_p_over_2_5").alias("p_over"),
        pl.col("dc_lambda_home").alias("home_xg"),
        pl.col("dc_lambda_away").alias("away_xg"),
    )
    return _with_raw(df)


PREDICTORS: dict[str, Predictor] = {
    "uniform": uniform,
    "climatology": climatology,
    "market": market,
    "dc": dixon_coles,
    "lgbm": lgbm.predictor,
    "kev": kevmodel.predictor,
    "ensemble": ensemble.predictor,
}
