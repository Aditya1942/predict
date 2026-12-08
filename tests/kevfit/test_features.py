from datetime import date

import polars as pl
import pytest
from polars.testing import assert_frame_equal

from kevfit import features
from kevfit.matches import SCHEMA
from tests.kevfit.synthetic import league, perturb_from

LEAGUE = league()
FULL = features.build(LEAGUE)
SAMPLE = LEAGUE.sample(25, seed=3)["match_id"].to_list() + [LEAGUE["match_id"][0], LEAGUE["match_id"][-1]]


def _row(frame: pl.DataFrame, match_id: str) -> pl.DataFrame:
    return frame.filter(pl.col("match_id") == match_id)


@pytest.mark.parametrize("match_id", SAMPLE)
def test_truncation_features_equal_on_history_cut_at_match_date(match_id):
    cutoff = _row(LEAGUE, match_id)["date"][0]
    cut = features.build(LEAGUE.filter(pl.col("date") <= cutoff))
    assert_frame_equal(_row(cut, match_id), _row(FULL, match_id))


@pytest.mark.parametrize("match_id", SAMPLE)
def test_perturbation_of_same_day_and_future_results_leaves_features_unchanged(match_id):
    cutoff = _row(LEAGUE, match_id)["date"][0]
    perturbed = features.build(perturb_from(LEAGUE, cutoff, seed=7))
    assert_frame_equal(_row(perturbed, match_id), _row(FULL, match_id))


def test_perturbing_the_past_does_change_features():
    """The perturbation test has teeth: changing earlier results must move later features."""
    last = LEAGUE["match_id"][-1]
    perturbed = features.build(perturb_from(LEAGUE, LEAGUE["date"][0], seed=7))
    assert not _row(perturbed, last).equals(_row(FULL, last))


def _tiny() -> pl.DataFrame:
    """Team A plays three Matches; checks values by hand."""
    specs = [
        (date(2024, 8, 1), "A", "B", 2, 0, 1.5, 0.5, 200, 20, 6, 300, 10, 4),
        (date(2024, 8, 5), "C", "A", 1, 1, 1.0, 1.0, 150, 30, 5, 250, 25, 2),
        (date(2024, 8, 30), "A", "D", 0, 0, None, None, None, None, None, None, None, None),
        (date(2024, 9, 2), "A", "B", 3, 1, 2.0, 0.4, 100, 20, 8, 200, 20, 1),
    ]
    rows = []
    for d, h, a, hg, ag, hx, ax, hatt, hdef, hdeep, aatt, adef, adeep in specs:
        r = dict.fromkeys(SCHEMA)
        r.update(
            match_id=f"{d}:{h}:{a}",
            league="X",
            season=2024,
            date=d,
            home=h,
            away=a,
            home_goals=hg,
            away_goals=ag,
            home_npxg=hx,
            away_npxg=ax,
            home_ppda_att=hatt,
            home_ppda_def=hdef,
            home_deep=hdeep,
            away_ppda_att=aatt,
            away_ppda_def=adef,
            away_deep=adeep,
            odds_home=2.0,
            odds_draw=4.0,
            odds_away=4.0,
            odds_over_2_5=2.0,
            odds_under_2_5=2.0,
        )
        rows.append(r)
    return pl.DataFrame(rows, schema=SCHEMA)


def test_rolling_values_by_hand():
    f = features.build(_tiny())
    first, second, third, fourth = f.iter_rows(named=True)
    assert first["home_n_5"] == 0 and first["home_npxg_5"] is None and first["home_rest_days"] is None
    # A's 2nd Match (away at C): one prior Match, npxG 1.5, conceded 0.5, deep 6 vs 4
    assert second["away_n_5"] == 1 and second["away_npxg_5"] == 1.5 and second["away_npxga_5"] == 0.5
    assert second["away_deep_share_10"] == pytest.approx(6 / 10)
    assert second["away_ppda_10"] == pytest.approx(200 / 20) and second["away_ppda_allowed_10"] == 300 / 10
    assert second["away_rest_days"] == 4
    # A's 4th Match: 3 priors; the 3rd has no Understat data -> Understat means over 2, goals over 3
    assert fourth["home_n_5"] == 3
    assert fourth["home_npxg_5"] == pytest.approx((1.5 + 1.0) / 2)
    assert fourth["home_gf_5"] == pytest.approx((2 + 1 + 0) / 3)
    assert fourth["home_ppda_10"] == pytest.approx((200 + 250) / (20 + 25))
    assert fourth["home_deep_share_10"] == pytest.approx((6 + 2) / (6 + 4 + 2 + 5))
    assert third["home_rest_days"] == 14  # 25 days, capped
    assert first["market_p_home"] == pytest.approx(0.5) and first["market_p_over_2_5"] == pytest.approx(0.5)


def test_team_twice_on_one_date_is_refused():
    twice = pl.concat(
        [_tiny(), _tiny().head(1).with_columns(pl.lit("dup").alias("match_id"), pl.lit("Z").alias("away"))]
    )
    with pytest.raises(ValueError, match="twice"):
        features.build(twice)


def test_rebuild_gives_same_parquet_hash_and_immutable_store(tmp_path):
    a = features.save(features.build(LEAGUE), tmp_path / "a", "snap")
    b = features.save(features.build(LEAGUE), tmp_path / "b", "snap")
    assert features.file_hash(a) == features.file_hash(b)
    assert features.save(features.build(LEAGUE), tmp_path / "a", "snap") == a  # same content: fine
    with pytest.raises(ValueError, match="FEATURE_VERSION"):
        features.save(features.build(league(seed=1)), tmp_path / "a", "snap")


def test_build_is_identical_across_processes(tmp_path):
    """Set iteration order follows PYTHONHASHSEED, so no float reduction may iterate a set. (Real data caught DC's
    promoted-team mean doing so: ~6 ULP-level diffs per build; this small fixture does not reproduce it, it guards the
    contract.)"""
    import os
    import subprocess
    import sys

    script = (
        "import sys; from kevfit import features; from tests.kevfit.synthetic import league; "
        "import polars as pl; m = league(seed=5, seasons=(2014, 2015, 2016)); "
        "new = {'Alpha': 'Golf', 'Bravo': 'Hotel', 'Charlie': 'India', 'Delta': 'Juliet'}; "
        "m = m.with_columns([pl.when(pl.col('season') == 2016).then(pl.col(c).replace(new)).otherwise(pl.col(c)) "
        ".alias(c) for c in ('home', 'away')]); "
        "print(features.file_hash(features.save(features.build(m), __import__('pathlib').Path(sys.argv[1]), 's')))"
    )
    hashes = set()
    for seed in ("1", "2", "3"):
        env = os.environ | {"PYTHONHASHSEED": seed}
        out = subprocess.run(
            [sys.executable, "-c", script, str(tmp_path / seed)], env=env, capture_output=True, text=True, check=True
        )
        hashes.add(out.stdout.strip())
    assert len(hashes) == 1
