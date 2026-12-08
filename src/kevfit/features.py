"""Matches frame -> Point-in-time features frame (one row per Match). The leakage tests target `build`.

Every feature of a Match uses only Matches dated strictly before it. A team plays at most one league Match per
date (checked), so "the team's earlier rows" is exactly "strictly before this date".

Per side (`home_` / `away_` prefix):
- rolling windows 5 and 10 over the team's own last N league Matches (any venue, across seasons): mean npxG,
  npxGA, goals for, goals against, and `n_<N>` (Matches in the window). Understat means skip Matches without
  Understat data (gap seasons, placeholder) and are null when none in the window has it.
- `deep_share_10`: Σdeep / Σ(deep + deep_allowed) over the 10-Match window.
- `ppda_10` / `ppda_allowed_10`: ratio of sums (passes / defensive actions) over the 10-Match window.
- `rest_days`: days since the team's previous league Match, capped at 14; null for its first Match.
Pi-ratings (`home_pi_home`, `home_pi_away`, `away_pi_home`, `away_pi_away`): see `kevfit.pi`.
Dixon-Coles (`dc_lambda_home/away`, `dc_p_home/draw/away/over_2_5`): see `kevfit.dc`.
Market (`market_`): pre-match odds proportionally de-vigged; null when missing.
"""

import hashlib
from pathlib import Path

import polars as pl

from kevfit import dc, pi

FEATURE_VERSION = 4  # bump whenever `build`'s output changes; part of the feature file name
WINDOWS = (5, 10)
REST_CAP = 14
_ID_COLUMNS = ("match_id", "league", "season", "date", "home", "away")


def build(matches: pl.DataFrame) -> pl.DataFrame:
    long = _team_rows(matches)
    _check_one_match_per_day(long)
    rolled = _rolling(long)
    sides = [
        rolled.filter(pl.col("side") == side)
        .drop("side", "team")
        .rename(lambda c, side=side: c if c == "match_id" else f"{side}_{c}")
        for side in ("home", "away")
    ]
    out = matches.select(*_ID_COLUMNS).join(sides[0], on="match_id", how="left", maintain_order="left")
    out = out.join(sides[1], on="match_id", how="left", maintain_order="left")
    out = out.join(pi.ratings(matches), on="match_id", how="left", maintain_order="left")
    out = out.join(dc.features(matches), on="match_id", how="left", maintain_order="left")
    return out.join(_market(matches), on="match_id", how="left", maintain_order="left")


def _team_rows(m: pl.DataFrame) -> pl.DataFrame:
    """Two rows per Match, one per team, with that team's for/against values."""

    def side(team: str, opp: str) -> pl.DataFrame:
        return m.select(
            "match_id",
            "date",
            pl.col(team).alias("team"),
            pl.lit(team).alias("side"),
            pl.col(f"{team}_npxg").alias("npxg"),
            pl.col(f"{opp}_npxg").alias("npxga"),
            pl.col(f"{team}_goals").cast(pl.Float64).alias("gf"),
            pl.col(f"{opp}_goals").cast(pl.Float64).alias("ga"),
            pl.col(f"{team}_deep").cast(pl.Float64).alias("deep"),
            pl.col(f"{opp}_deep").cast(pl.Float64).alias("deep_allowed"),
            pl.col(f"{team}_ppda_att").cast(pl.Float64).alias("ppda_att"),
            pl.col(f"{team}_ppda_def").cast(pl.Float64).alias("ppda_def"),
            pl.col(f"{opp}_ppda_att").cast(pl.Float64).alias("ppda_allowed_att"),
            pl.col(f"{opp}_ppda_def").cast(pl.Float64).alias("ppda_allowed_def"),
        )

    return pl.concat([side("home", "away"), side("away", "home")]).sort("team", "date")


def _check_one_match_per_day(long: pl.DataFrame) -> None:
    dupes = long.group_by("team", "date").len().filter(pl.col("len") > 1)
    if dupes.height:
        raise ValueError(f"a team plays twice on one date: {dupes.head(3).rows()}")


def _prior_sum(column: str, window: int) -> pl.Expr:
    """Sum of the team's previous `window` values (nulls count as 0)."""
    return pl.col(column).fill_null(0).shift(1).rolling_sum(window, min_samples=1).over("team")


def _prior_count(column: str, window: int) -> pl.Expr:
    """How many of the team's previous `window` Matches have `column`."""
    return pl.col(column).is_not_null().cast(pl.Int32).shift(1).rolling_sum(window, min_samples=1).over("team")


def _ratio(num: pl.Expr, den: pl.Expr) -> pl.Expr:
    return pl.when(den > 0).then(num / den).otherwise(None)


def _rolling(long: pl.DataFrame) -> pl.DataFrame:
    exprs: list[pl.Expr] = []
    for w in WINDOWS:
        exprs.append(
            pl.col("gf")
            .is_not_null()
            .cast(pl.Int32)
            .shift(1)
            .rolling_sum(w, min_samples=1)
            .over("team")
            .fill_null(0)
            .alias(f"n_{w}")
        )
        for metric in ("npxg", "npxga", "gf", "ga"):
            exprs.append(_ratio(_prior_sum(metric, w), _prior_count(metric, w)).alias(f"{metric}_{w}"))
    exprs += [
        _ratio(_prior_sum("deep", 10), _prior_sum("deep", 10) + _prior_sum("deep_allowed", 10)).alias("deep_share_10"),
        _ratio(_prior_sum("ppda_att", 10), _prior_sum("ppda_def", 10)).alias("ppda_10"),
        _ratio(_prior_sum("ppda_allowed_att", 10), _prior_sum("ppda_allowed_def", 10)).alias("ppda_allowed_10"),
        (pl.col("date") - pl.col("date").shift(1).over("team"))
        .dt.total_days()
        .clip(upper_bound=REST_CAP)
        .cast(pl.Int32)
        .alias("rest_days"),
    ]
    keep = ["match_id", "side", "team"]
    return long.with_columns(exprs).select(*keep, *[e.meta.output_name() for e in exprs])


def _market(m: pl.DataFrame) -> pl.DataFrame:
    inv = [1 / pl.col(c) for c in ("odds_home", "odds_draw", "odds_away")]
    total = inv[0] + inv[1] + inv[2]
    over, under = 1 / pl.col("odds_over_2_5"), 1 / pl.col("odds_under_2_5")
    return m.select(
        "match_id",
        (inv[0] / total).alias("market_p_home"),
        (inv[1] / total).alias("market_p_draw"),
        (inv[2] / total).alias("market_p_away"),
        (over / (over + under)).alias("market_p_over_2_5"),
    )


def store_path(root: Path, snapshot: str) -> Path:
    return root / "features" / f"{snapshot}-v{FEATURE_VERSION}.parquet"


def save(features: pl.DataFrame, root: Path, snapshot: str) -> Path:
    """One immutable Parquet per (snapshot, FEATURE_VERSION). An existing file must hold identical features:
    different output under the same version means `build` changed without a version bump, so it is refused."""
    path = store_path(root, snapshot)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".parquet.part")
    features.write_parquet(tmp, statistics=False)
    if path.exists():
        same = file_hash(path) == file_hash(tmp)
        tmp.unlink()
        if not same:
            raise ValueError(f"{path} holds different features; bump FEATURE_VERSION when `build` changes")
        return path
    tmp.replace(path)
    return path


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
