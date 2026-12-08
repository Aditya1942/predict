"""Runs: a named forecaster variant declared in `experiments/<name>.toml`, and its directory of outputs.

Run directory (`<kevfit home>/runs/<name>/`): `manifest.json`, `predictions/{development,test}.parquet`.
A Run name is never reused, and its test predictions are made once: there is no override.
"""

import hashlib
import json
import platform
import subprocess
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from typing import Any

import polars as pl

from kevfit.splits import Split

PREDICTION_SCHEMA: dict[str, pl.DataType] = {
    "match_id": pl.String,
    "league": pl.String,
    "season": pl.Int32,
    "date": pl.Date,
    "raw_p_home": pl.Float64,
    "raw_p_draw": pl.Float64,
    "raw_p_away": pl.Float64,
    "p_home": pl.Float64,
    "p_draw": pl.Float64,
    "p_away": pl.Float64,
    "raw_p_over": pl.Float64,
    "p_over": pl.Float64,
    "home_xg": pl.Float64,
    "away_xg": pl.Float64,
    **{f"{side}_tier_{k}": pl.Float64 for side in ("home", "away") for k in range(5)},  # Kev only
}
_PACKAGES = ("predict", "polars", "numpy", "scipy", "lightgbm", "optuna", "mlx", "mlx-lm", "modal")


class RunError(Exception):
    pass


@dataclass(frozen=True)
class RunConfig:
    name: str
    kind: str
    seed: int = 0
    options: dict[str, Any] = field(default_factory=dict)
    config_hash: str = ""

    @classmethod
    def load(cls, path: Path) -> "RunConfig":
        raw = path.read_bytes()
        data = tomllib.loads(raw.decode("utf-8"))
        if "kind" not in data:
            raise RunError(f"{path}: missing `kind`")
        options = {k: v for k, v in data.items() if k not in ("kind", "seed")}
        return cls(path.stem, data["kind"], int(data.get("seed", 0)), options, hashlib.sha256(raw).hexdigest())


# A predictor turns the Matches of one split into a frame with `match_id` and any PREDICTION_SCHEMA columns.
# Arguments: (the split's Matches, all Matches, the split, the Run config). Fitting may only use the train and
# calibration seasons of "all Matches"; development choices may use development.
Predictor = Callable[[pl.DataFrame, pl.DataFrame, Split, RunConfig], pl.DataFrame]


class RunStore:
    def __init__(self, root: Path, repo: Path | None = None) -> None:
        self._root = root
        self._repo = repo

    def dir(self, name: str) -> Path:
        return self._root / name

    def names(self) -> list[str]:
        if not self._root.exists():
            return []
        return sorted(p.name for p in self._root.iterdir() if (p / "manifest.json").exists())

    def manifest(self, name: str) -> dict:
        return json.loads((self.dir(name) / "manifest.json").read_text())

    def predictions(self, name: str, split: Split) -> pl.DataFrame | None:
        path = self.dir(name) / "predictions" / f"{split}.parquet"
        return pl.read_parquet(path) if path.exists() else None

    def create(
        self, config: RunConfig, snapshot: str, development: pl.DataFrame, model: dict[str, Any] | None = None
    ) -> Path:
        """New Run with its development predictions. Refuses an existing name."""
        run_dir = self.dir(config.name)
        if run_dir.exists():
            raise RunError(f"Run {config.name!r} already exists at {run_dir}; Run names are never reused")
        (run_dir / "predictions").mkdir(parents=True)
        _write_predictions(run_dir, "development", development)
        manifest = {
            "name": config.name,
            "kind": config.kind,
            "seed": config.seed,
            "options": config.options,
            "config_hash": config.config_hash,
            "snapshot": snapshot,
            **_git(self._repo),
            "python": platform.python_version(),
            "packages": _versions(),
            "created_at": _now(),
            "predicted_at": {"development": _now()},
        }
        if model is not None:
            manifest["model"] = model  # fitted parameters / temperatures / checkpoint ref, written by the predictor
        _write_manifest(run_dir, manifest)
        return run_dir

    def add_test(self, config: RunConfig, snapshot: str, test: pl.DataFrame) -> Path:
        """Test predictions, once. The config and data snapshot must be the ones the Run was created with."""
        run_dir = self.dir(config.name)
        if not (run_dir / "manifest.json").exists():
            raise RunError(f"Run {config.name!r} does not exist; run `kevfit run {config.name}` first")
        path = run_dir / "predictions" / "test.parquet"
        if path.exists():
            raise RunError(f"Run {config.name!r} already has test predictions; the test season is predicted once")
        manifest = self.manifest(config.name)
        if manifest["config_hash"] != config.config_hash:
            raise RunError(f"experiments/{config.name}.toml changed since the Run was created; make a new Run")
        if manifest["snapshot"] != snapshot:
            raise RunError(f"data snapshot is {snapshot}, the Run was created on {manifest['snapshot']}")
        _write_predictions(run_dir, "test", test)
        manifest["predicted_at"]["test"] = _now()
        manifest["test_git"] = _git(self._repo)
        _write_manifest(run_dir, manifest)
        return path


def frame(matches: pl.DataFrame, predicted: pl.DataFrame) -> pl.DataFrame:
    """Predictor output joined to Match metadata, every PREDICTION_SCHEMA column present, Match order kept."""
    if predicted.height != matches.height or predicted["match_id"].n_unique() != predicted.height:
        raise RunError("a predictor must return exactly one row per Match")
    base = matches.select("match_id", "league", "season", "date").with_columns(pl.col("season").cast(pl.Int32))
    out = base.join(predicted, on="match_id", how="left", maintain_order="left")
    missing = [pl.lit(None, dtype=t).alias(c) for c, t in PREDICTION_SCHEMA.items() if c not in out.columns]
    return out.with_columns(missing).select([pl.col(c).cast(t) for c, t in PREDICTION_SCHEMA.items()])


def _write_predictions(run_dir: Path, split: Split, predictions: pl.DataFrame) -> None:
    if list(predictions.schema) != list(PREDICTION_SCHEMA):
        raise RunError("predictions must use PREDICTION_SCHEMA (build them with runs.frame)")
    predictions.write_parquet(run_dir / "predictions" / f"{split}.parquet")


def _write_manifest(run_dir: Path, manifest: dict) -> None:
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _versions() -> dict[str, str]:
    out = {}
    for package in _PACKAGES:
        try:
            out[package] = metadata.version(package)
        except metadata.PackageNotFoundError:
            continue
    return out


def _git(repo: Path | None) -> dict[str, Any]:
    try:
        sha = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True
        ).stdout.strip()
        dirty = bool(
            subprocess.run(
                ["git", "status", "--porcelain", "--untracked-files=no"],
                cwd=repo,
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
        )
    except (OSError, subprocess.CalledProcessError):
        return {"git_sha": None, "git_dirty": None}
    return {"git_sha": sha, "git_dirty": dirty}
