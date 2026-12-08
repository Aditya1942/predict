import json
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from kevfit import kevmodel
from kevfit.runs import RunConfig, RunError
from tests.kevfit.synthetic import league

SEASONS = (2014, 2015, 2023, 2024, 2025)
KEYS = {
    "result": ["home", "draw", "away"],
    "home_xg": ["0", "1", "2", "3", "4"],
    "away_xg": ["0", "1", "2", "3", "4"],
    "over_2_5": ["false", "true"],
}
SCALE = {"result": 2.0, "home_xg": 0.5, "away_xg": 1.0, "over_2_5": 3.0}  # true temperature per question


def _rows(ids: list[str], seed: int, shuffle_keys: bool = False) -> list[dict]:
    """Rows whose labels are drawn from softmax(z / SCALE[q]): the per-question temperature that fits is SCALE[q]."""
    rng = np.random.default_rng(seed)
    shuffler = np.random.default_rng(seed + 1000)
    out = []
    for i in ids:
        for q, keys in KEYS.items():
            z = rng.normal(0, 2, len(keys))
            p = np.exp(z / SCALE[q]) / np.exp(z / SCALE[q]).sum()
            label = int(rng.choice(len(keys), p=p))
            order = list(range(len(keys)))
            if shuffle_keys:
                shuffler.shuffle(order)
            out.append(
                {
                    "id": i,
                    "question": q,
                    "keys": [keys[k] for k in order],
                    "logits": [float(z[k]) for k in order],
                    "label": order.index(label),
                    "p": [],
                }
            )
    return out


def _write(path: Path, rows: list[dict]) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / "rows.json").write_text(json.dumps(rows))
    return path / "rows.json"


def test_read_rows_reorders_keys_to_canonical(tmp_path):
    rows = _rows(["a", "b"], 0)
    shuffled = _rows(["a", "b"], 0, shuffle_keys=True)
    x = kevmodel.read_rows(_write(tmp_path / "x", rows))
    y = kevmodel.read_rows(_write(tmp_path / "y", shuffled))
    for q in KEYS:
        assert np.array_equal(x.y[q], y.y[q]) and np.array_equal(x.z[q], y.z[q])
    assert x.ids["result"] == ["a", "b"]


def test_read_rows_needs_logits(tmp_path):
    rows = _rows(["a"], 0)
    del rows[0]["logits"]
    with pytest.raises(RunError, match="logits"):
        kevmodel.read_rows(_write(tmp_path, rows))


def test_per_question_temperatures_win_when_scales_differ(tmp_path):
    cal = kevmodel.read_rows(_write(tmp_path / "c", _rows([f"c{i}" for i in range(4000)], 1)))
    dev = kevmodel.read_rows(_write(tmp_path / "d", _rows([f"d{i}" for i in range(2000)], 2)))
    out = kevmodel.calibrate(cal, dev)
    for q, t in SCALE.items():
        assert out["per_question"][q] == pytest.approx(t, rel=0.15)
    assert out["chosen"] == "per_question"
    assert out["development_logloss"]["per_question"] < out["development_logloss"]["global"]


def test_frame_probabilities_and_continuous_xg(tmp_path):
    logits = kevmodel.read_rows(_write(tmp_path, _rows(["a", "b", "c"], 3)))
    means = {"home_xg": [0.5, 1.0, 1.5, 2.1, 2.9], "away_xg": [0.5, 1.0, 1.5, 2.1, 2.9]}
    f = kevmodel.frame(logits, dict.fromkeys(KEYS, 1.0), means)
    assert np.allclose((f["p_home"] + f["p_draw"] + f["p_away"]).to_numpy(), 1)
    assert f["p_home"].equals(f["raw_p_home"])  # T = 1
    tiers = f.select([f"home_tier_{k}" for k in range(5)]).to_numpy()
    assert np.allclose(f["home_xg"].to_numpy(), tiers @ np.array(means["home_xg"]))


def test_drift_passes_on_identical_rows_and_fails_on_shifted(tmp_path):
    rows = _rows([f"r{i}" for i in range(20)], 4)
    a = kevmodel.read_rows(_write(tmp_path / "a", rows))
    assert kevmodel.drift(a, a)["pass"]
    shifted = [{**r, "logits": [v + (0.3 if j == 0 else 0) for j, v in enumerate(r["logits"])]} for r in rows]
    b = kevmodel.read_rows(_write(tmp_path / "b", shifted))
    assert not kevmodel.drift(a, b)["pass"]


def test_predictor_development_then_test(tmp_path, monkeypatch):
    monkeypatch.setenv("KEVFIT_HOME", str(tmp_path / "home"))
    history = league(seed=2, seasons=SEASONS).with_columns(
        pl.lit("PL").alias("league"), pl.col("match_id").str.replace("^X:", "PL:")
    )
    ids = {s: history.filter(pl.col("season") == s)["match_id"].to_list() for s in (2023, 2024, 2025)}
    run = tmp_path / "run"
    _write(run / "calibration", _rows(ids[2023], 5))
    _write(run / "development", _rows(ids[2024], 6))
    config = RunConfig("kev-x", "kev", 0, {"run_dir": str(run)}, "h1")
    dev = kevmodel.predictor(history.filter(pl.col("season") == 2024), history, "development", config)
    assert dev.height == len(ids[2024])
    meta = json.loads((tmp_path / "home" / "models" / "kev-x" / "kev.json").read_text())
    assert meta["calibration"]["chosen"] in ("global", "per_question") and meta["kev_ref"] == kevmodel.KEV_REF

    test_part = history.filter(pl.col("season") == 2025)
    with pytest.raises(RunError, match="drift"):
        kevmodel.predictor(test_part, history, "test", config)
    kevmodel.drift_path(config).write_text(json.dumps({"pass": True}))
    _write(run / "test", _rows(ids[2025], 7))
    assert kevmodel.predictor(test_part, history, "test", config).height == len(ids[2025])
    with pytest.raises(RunError, match="changed"):
        kevmodel.predictor(test_part, history, "test", RunConfig("kev-x", "kev", 0, {"run_dir": str(run)}, "h2"))


def test_zero_shot_reads_baseline_rows(tmp_path):
    config = RunConfig("kev-zero", "kev", 0, {"run_dir": str(tmp_path), "rows": "baseline"}, "h")
    assert kevmodel.rows_path(config, "development") == tmp_path / "baseline" / "development" / "rows.json"
    assert kevmodel.rows_path(config, "test") == tmp_path / "baseline-test" / "rows.json"
    assert kevmodel.drift_path(config) == tmp_path / "baseline-drift.json"
