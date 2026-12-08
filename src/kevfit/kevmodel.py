"""Kev Runs from kev's scored rows: temperatures, prediction frames, MLX drift check, local MLX scoring.

kev writes one row per (record, question) to `<dir>/rows.json` with the option `keys`, raw `logits` (temperature 1) and
the record id (= match_id). The Modal wrapper (`vendor/kev/kev_modal.py`) scores calibration + development for the
fine-tuned checkpoint under `<run dir>/{calibration,development}/` and for the init checkpoint (zero-shot) under
`<run dir>/baseline/{calibration,development}/`. Test rows come from `score_local` (MLX on the Mac) under
`<run dir>/[baseline-]test/`.

Calibration: kev's single global temperature (refit here on the same calibration rows, pooled over all questions) vs
one temperature per question; the one with lower development Log-Loss (pooled over the four questions) is used.
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl
from scipy.optimize import minimize_scalar
from scipy.special import log_softmax, softmax

from kevfit import features, paths, state
from kevfit.runs import RunConfig, RunError
from kevfit.splits import Split

KEV_REF = "0588f85f17efe63b02b759afce26e2a40e5fad52"
QUESTIONS = ("result", "home_xg", "away_xg", "over_2_5")
_KEYS = {
    "result": ["home", "draw", "away"],
    "home_xg": [str(k) for k in range(len(state.TIER_CRITERIA))],
    "away_xg": [str(k) for k in range(len(state.TIER_CRITERIA))],
    "over_2_5": ["false", "true"],
}
DRIFT_RECORDS = 200
DRIFT_MAX, DRIFT_MEAN = 0.02, 0.005


@dataclass(frozen=True)
class Logits:
    """Per question: match ids, logits [n, k] in canonical option order, labels (option index)."""

    ids: dict[str, list[str]]
    z: dict[str, np.ndarray]
    y: dict[str, np.ndarray]


def read_rows(path: Path) -> Logits:
    rows = json.loads(Path(path).read_text())
    ids: dict[str, list[str]] = {q: [] for q in QUESTIONS}
    z: dict[str, list[list[float]]] = {q: [] for q in QUESTIONS}
    y: dict[str, list[int]] = {q: [] for q in QUESTIONS}
    for r in rows:
        q = r["question"]
        if q not in _KEYS:
            raise RunError(f"{path}: unexpected question {q!r}")
        if "logits" not in r:
            raise RunError(f"{path}: rows carry no raw logits; score with temperature 1")
        keys = [str(k).lower() for k in r["keys"]]
        if sorted(keys) != sorted(_KEYS[q]):
            raise RunError(f"{path}: {q} keys {keys} != {_KEYS[q]}")
        order = [keys.index(k) for k in _KEYS[q]]
        ids[q].append(r["id"])
        z[q].append([r["logits"][i] for i in order])
        y[q].append(order.index(r["label"]) if isinstance(r["label"], int) else _KEYS[q].index(str(r["label"]).lower()))
    lens = {len(v) for v in ids.values()}
    if len(lens) != 1:
        raise RunError(f"{path}: questions have different row counts")
    return Logits(
        ids, {q: np.asarray(v, dtype=np.float64) for q, v in z.items()}, {q: np.asarray(v) for q, v in y.items()}
    )


def _nll(z: np.ndarray, y: np.ndarray, t: float) -> np.ndarray:
    return -log_softmax(z / t, axis=1)[np.arange(len(y)), y]


def _fit(nll_of_t: Any) -> float:
    return float(minimize_scalar(nll_of_t, bounds=(0.05, 20.0), method="bounded", options={"xatol": 1e-6}).x)


def fit_global(cal: Logits) -> float:
    """One temperature, pooled NLL over every question row (kev's micro fit)."""
    return _fit(lambda t: float(np.mean(np.concatenate([_nll(cal.z[q], cal.y[q], t) for q in QUESTIONS]))))


def fit_per_question(cal: Logits) -> dict[str, float]:
    return {q: _fit(lambda t, q=q: float(np.mean(_nll(cal.z[q], cal.y[q], t)))) for q in QUESTIONS}


def pooled_logloss(logits: Logits, temperature: dict[str, float]) -> float:
    return float(np.mean(np.concatenate([_nll(logits.z[q], logits.y[q], temperature[q]) for q in QUESTIONS])))


def calibrate(cal: Logits, dev: Logits) -> dict[str, Any]:
    g = fit_global(cal)
    glob = dict.fromkeys(QUESTIONS, g)
    per = fit_per_question(cal)
    scores = {"global": pooled_logloss(dev, glob), "per_question": pooled_logloss(dev, per)}
    chosen = "per_question" if scores["per_question"] < scores["global"] else "global"
    return {
        "global": g,
        "per_question": per,
        "development_logloss": scores,
        "chosen": chosen,
        "temperature": per if chosen == "per_question" else glob,
    }


def frame(logits: Logits, temperature: dict[str, float], tier_means: dict[str, list[float]]) -> pl.DataFrame:
    """One row per Match: raw (T = 1) and calibrated result / over probabilities, calibrated tier probabilities and
    continuous xG = Σ p_k m_k."""
    ids = logits.ids["result"]
    cols: dict[str, Any] = {"match_id": ids}
    for q in QUESTIONS:
        if logits.ids[q] != ids:
            raise RunError("questions are not aligned by record")
    raw_r, cal_r = softmax(logits.z["result"], axis=1), softmax(logits.z["result"] / temperature["result"], axis=1)
    for i, k in enumerate(("home", "draw", "away")):
        cols[f"raw_p_{k}"], cols[f"p_{k}"] = raw_r[:, i], cal_r[:, i]
    over = logits.z["over_2_5"]
    cols["raw_p_over"] = softmax(over, axis=1)[:, 1]
    cols["p_over"] = softmax(over / temperature["over_2_5"], axis=1)[:, 1]
    for side in ("home", "away"):
        q = f"{side}_xg"
        p = softmax(logits.z[q] / temperature[q], axis=1)
        for k in range(p.shape[1]):
            cols[f"{side}_tier_{k}"] = p[:, k]
        cols[f"{side}_xg"] = p @ np.asarray(tier_means[q])
    return pl.DataFrame(cols)


def drift(modal: Logits, local: Logits) -> dict[str, Any]:
    """Max and mean |Δp| per option (T = 1) over the records both scored."""
    deltas = []
    for q in QUESTIONS:
        index = {m: i for i, m in enumerate(modal.ids[q])}
        rows = [(index[m], j) for j, m in enumerate(local.ids[q]) if m in index]
        if not rows:
            continue
        a = softmax(modal.z[q][[i for i, _ in rows]], axis=1)
        b = softmax(local.z[q][[j for _, j in rows]], axis=1)
        deltas.append(np.abs(a - b).ravel())
    if not deltas:
        raise RunError("no common records between the Modal and the local rows")
    d = np.concatenate(deltas)
    out = {
        "n_records": len(set(local.ids["result"]) & set(modal.ids["result"])),
        "max": float(d.max()),
        "mean": float(d.mean()),
    }
    out["pass"] = out["max"] <= DRIFT_MAX and out["mean"] <= DRIFT_MEAN
    return out


# --- Run predictor -------------------------------------------------------------------------------------------------


def run_dir(config: RunConfig) -> Path:
    where = config.options.get("run_dir")
    if not where:
        raise RunError(f"experiments/{config.name}.toml needs run_dir (the pulled kev run directory)")
    return Path(str(where)).expanduser()


def _zero_shot(config: RunConfig) -> bool:
    """`rows = "baseline"`: the init checkpoint's rows (zero-shot Kev); default: the fine-tuned checkpoint's."""
    return config.options.get("rows") == "baseline"


def rows_path(config: RunConfig, split: str) -> Path:
    """Modal: `[baseline/]{calibration,development}/rows.json`; local MLX: `[baseline-]{test,mlx-development}/`."""
    if split in ("calibration", "development"):
        return run_dir(config) / ("baseline" if _zero_shot(config) else "") / split / "rows.json"
    return run_dir(config) / f"{'baseline-' if _zero_shot(config) else ''}{split}" / "rows.json"


def checkpoint(config: RunConfig) -> str:
    """Checkpoint to score locally: the `checkpoint` option (e.g. a Hub id for zero-shot) or `<run dir>/checkpoint`."""
    return str(config.options.get("checkpoint") or run_dir(config) / "checkpoint")


def checkpoint_ref(config: RunConfig) -> dict[str, str | None]:
    """Path and sha256 over (relative path, file sha256) of a local checkpoint directory; a Hub id has no hash."""
    where = Path(checkpoint(config))
    if not where.is_dir():
        return {"path": str(where), "sha256": None}
    h = hashlib.sha256()
    for f in sorted(p for p in where.rglob("*") if p.is_file()):
        h.update(str(f.relative_to(where)).encode() + b"\0" + hashlib.sha256(f.read_bytes()).digest())
    return {"path": str(where), "sha256": h.hexdigest()}


def drift_path(config: RunConfig) -> Path:
    return run_dir(config) / f"{'baseline-' if _zero_shot(config) else ''}drift.json"


def predictor(matches: pl.DataFrame, history: pl.DataFrame, split: Split, config: RunConfig) -> pl.DataFrame:
    """`kind = "kev"`. Development: fit temperatures on calibration rows, choose on development, store them. Test:
    reuse the stored temperatures on locally (MLX) scored test rows; refuses without a passed drift check."""
    feats = features.build(history)
    tiers = state.tier_stats(feats, history).mean_xg
    store = paths.home() / "models" / config.name
    meta_path = store / "kev.json"
    if split == "development":
        cal, dev = read_rows(rows_path(config, "calibration")), read_rows(rows_path(config, "development"))
        calibration = calibrate(cal, dev)
        store.mkdir(parents=True, exist_ok=True)
        meta = {
            "run": config.name,
            "config_hash": config.config_hash,
            "kev_ref": KEV_REF,
            "run_dir": str(run_dir(config)),
            "checkpoint": checkpoint_ref(config),
            "calibration": calibration,
            "tier_means": tiers,
        }
        meta_path.write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
        logits = dev
    elif split == "test":
        if not meta_path.exists():
            raise RunError(f"run `kevfit run {config.name}` first (no stored temperatures)")
        meta = json.loads(meta_path.read_text())
        if meta["config_hash"] != config.config_hash:
            raise RunError(f"experiments/{config.name}.toml changed since its temperatures were fit")
        check = drift_path(config)
        if not check.exists() or not json.loads(check.read_text())["pass"]:
            raise RunError(f"{config.name}: MLX drift check missing or failed ({check}); no test scoring")
        logits = read_rows(rows_path(config, "test"))
        tiers = meta["tier_means"]
        calibration = meta["calibration"]
    else:
        raise RunError(f"Kev Runs predict development or test, not {split}")
    out = frame(logits, calibration["temperature"], tiers)
    wanted = set(matches["match_id"].to_list())
    out = out.filter(pl.col("match_id").is_in(list(wanted)))
    if out.height != len(wanted):
        raise RunError(f"{config.name}: kev rows cover {out.height} of {len(wanted)} {split} Matches")
    return out


# --- local MLX scoring (needs the kev-mlx extra and kev installed at KEV_REF) ---------------------------------------


def score_local(checkpoint: str, records: list[dict[str, Any]], out: Path, max_state: int = state.MAX_STATE) -> Logits:
    """Score records with kev's LocalPredictor on the MLX backend at temperature 1, admitting States up to
    `max_state` tokens (kev.benchmark --data would skip them: it scores --data within the 384-token context)."""
    try:
        from kev.benchmark import evaluate_records
        from kev.checkpoint import LoadOptions
        from kev.model import training_context
        from kev.predictors import LocalPredictor
    except ImportError as exc:  # pragma: no cover - depends on the local kev install
        raise RunError(f"kev is not installed (git install at {KEV_REF[:7]} + the kev-mlx extra): {exc}") from exc
    predictor = LocalPredictor(
        checkpoint,
        "mps",
        LoadOptions(temperature=1.0, backend="mlx"),
        context={**training_context(max_state), "truncate": False},
    )
    evaluate_records(records, predictor, out)
    return read_rows(out / "rows.json")


def load_jsonl(path: Path, limit: int | None = None) -> list[dict[str, Any]]:
    from kev.data import load_records  # kev fills the _meta defaults its scorer needs

    records = load_records(path)
    return records[:limit] if limit else records
