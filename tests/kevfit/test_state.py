import json

import polars as pl
import pytest

from kevfit import features, state
from tests.kevfit.synthetic import league

SEASONS = (2014, 2015, 2023, 2024, 2025)


@pytest.fixture(scope="module")
def data() -> tuple[pl.DataFrame, pl.DataFrame]:
    m = league(seed=3, seasons=SEASONS).with_columns(
        pl.lit("PL").alias("league"), pl.col("match_id").str.replace("^X:", "PL:")
    )
    return features.build(m), m


def _words(text: str) -> int:
    return len(text.split())


def test_tiers_use_inclusive_lower_bounds():
    assert [state.tier(x) for x in (0.0, 0.74, 0.75, 1.249, 1.25, 1.75, 2.49, 2.5, 4.0)] == [0, 0, 1, 1, 2, 3, 3, 4, 4]


def test_records_cover_split_matches_with_xg_only(data):
    feats, m = data
    recs = list(state.records(feats, m, "train"))
    expected = m.filter((pl.col("season") == 2015) & pl.col("home_xg").is_not_null() & pl.col("away_xg").is_not_null())
    assert [r["_meta"]["id"] for r in recs] == expected["match_id"].to_list()
    with pytest.raises(ValueError, match="no records"):
        list(state.records(feats, m, "warmup"))


def test_labels(data):
    feats, m = data
    by_id = {r["match_id"]: r for r in m.iter_rows(named=True)}
    for r in state.records(feats, m, "development"):
        row = by_id[r["_meta"]["id"]]
        q = r["questions"]
        hg, ag = row["home_goals"], row["away_goals"]
        assert q["result"]["label"] == ("home" if hg > ag else "away" if ag > hg else "draw")
        assert q["over_2_5"]["label"] is (hg + ag >= 3)
        assert q["home_xg"]["label"] == state.tier(row["home_xg"])
        assert q["away_xg"]["label"] == state.tier(row["away_xg"])
        assert q["home_xg"]["criteria"] == state.TIER_CRITERIA
        assert set(q["result"]["criteria"]) == {"home", "draw", "away"}


def test_state_layout_rounding_and_no_identity(data):
    feats, m = data
    recs = list(state.records(feats, m, "test"))
    s = recs[-1]["state"]
    assert list(s) == ["league", "home", "away", "dixon_coles", "market"]
    assert s["league"] == "Premier League"
    text = json.dumps([r["state"] for r in recs])
    for name in ("Alpha", "Bravo", "Foxtrot", "2025", "PL:"):
        assert name not in text
    for block in ("home", "away"):
        assert list(s[block]) == ["pi_home", "pi_away", "last_5", "last_10", "rest_days"]
        assert isinstance(s[block]["last_10"]["matches"], int) and isinstance(s[block]["rest_days"], int)
        assert s[block]["pi_home"] == round(s[block]["pi_home"], 2)
        assert s[block]["last_10"]["ppda"] == round(s[block]["last_10"]["ppda"], 1)
    assert all(v == round(v, 2) for v in s["dixon_coles"].values())


def test_missing_values_are_none(data):
    feats, m = data
    first = next(state.records(feats, m, "train"))  # season 2015 first date: rolling exists, but check None passthrough
    row = feats.filter(pl.col("match_id") == first["_meta"]["id"]).row(0, named=True)
    if row["market_p_home"] is None:
        assert first["state"]["market"]["p_home"] is None
    no_market = feats.with_columns(pl.lit(None, pl.Float64).alias("market_p_home"))
    rec = next(state.records(no_market, m, "train"))
    assert rec["state"]["market"]["p_home"] is None
    assert "p_home: \n" in state.render(rec["state"]) + "\n"


def test_ablation_variants(data):
    feats, m = data
    no_market = next(state.records(feats, m, "train", state.VARIANTS["no-market"]))["state"]
    no_dc = next(state.records(feats, m, "train", state.VARIANTS["no-dc"]))["state"]
    named = next(state.records(feats, m, "train", state.VARIANTS["names"]))
    assert "market" not in no_market and "dixon_coles" in no_market
    assert "dixon_coles" not in no_dc and "market" in no_dc
    assert list(named["state"]["home"])[0] == "team"
    home, away = named["_meta"]["id"].split(":")[2:]
    assert (named["state"]["home"]["team"], named["state"]["away"]["team"]) == (home, away)


def test_fields_match_state_values(data):
    feats, m = data
    f = state.fields(feats)
    row = f.row(f.height - 1, named=True)
    s = state.state(row)
    assert s["home"]["last_5"]["npxg_for"] == row["home_npxg_5"]
    assert s["market"]["p_over_2_5"] == row["market_p_over_2_5"]
    assert "home" not in f.columns  # names never reach LightGBM inputs


def test_render_matches_kev():
    s = {"league": "La Liga", "home": {"pi_home": 0.45, "rest_days": 7, "ppda_last_10": None}, "market": {"p": 0.5}}
    expected = "league: La Liga\nhome:\n  pi_home: 0.45\n  rest_days: 7\n  ppda_last_10: \nmarket:\n  p: 0.5"
    assert state.render(s) == expected


def test_gate_fails_over_limit_and_reports_lengths(data):
    feats, m = data
    recs = list(state.records(feats, m, "train"))
    lengths = state.gate(recs, _words, limit=1000)
    assert lengths.n == len(recs) and lengths.p99 <= lengths.max
    with pytest.raises(state.StateTooLong, match="exceed"):
        state.gate(recs, _words, limit=lengths.max - 1)


def test_tier_stats_and_continuous_xg(data):
    feats, m = data
    stats = state.tier_stats(feats, m)
    for qid in ("home_xg", "away_xg"):
        assert sum(stats.frequency[qid]) == pytest.approx(1.0)
        means = stats.mean_xg[qid]
        assert means == sorted(means)
        assert means[0] < 0.75 <= means[1] < 1.25 <= means[2] < 1.75 <= means[3] < 2.5 <= means[4]
    assert state.continuous_xg([0, 0, 1, 0, 0], stats.mean_xg["home_xg"]) == stats.mean_xg["home_xg"][2]


def test_write_produces_valid_kev_jsonl(data, tmp_path):
    feats, m = data
    summary = state.write(feats, m, tmp_path, _words)
    for split in state.RECORD_SPLITS:
        lines = (tmp_path / f"{split}.jsonl").read_text().splitlines()
        assert len(lines) == summary["splits"][split]["records"]
        rec = json.loads(lines[0])
        assert set(rec) == {"state", "questions", "_meta"}
        assert rec["questions"]["over_2_5"]["type"] == "noul"
    assert json.loads((tmp_path / "build.json").read_text())["tiers"]["train_n"] > 0


def test_write_refuses_overlong_states_before_writing(data, tmp_path, monkeypatch):
    feats, m = data
    monkeypatch.setattr(state, "MAX_STATE", 5)
    with pytest.raises(state.StateTooLong):
        state.write(feats, m, tmp_path, _words)
    assert not list(tmp_path.iterdir())
