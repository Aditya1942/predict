# Code layout, dependencies and data storage

Type: grilling
Status: resolved
Assignee: aditya
Blocked by: none

## Question

Where the offline pipeline lives and how it stores data: a new package inside this repo (for example `src/kevfit/`) or a separate project. How it relates to the existing `predict` CLI code: shared football-data client and `aliases.toml`, or separate. Which dependencies are optional extras (lightgbm, optuna, mlx/mlx-lm, kev, pandas or polars). Module boundaries (sources → feature store → state builder → JSONL → baselines → eval). Feature-store format (SQLite in `~/.predict` or parquet) and how raw Understat and football-data downloads are cached. bcompany ideas are rewritten, never copied.

## Context

Features: "Feature definitions and point-in-time contract". State and JSONL: "State JSON schema and question design". Vendored `kev_modal.py`: "Training configuration". Baseline: "Dixon-Coles + LightGBM baseline specification". Use the `codebase-design` skill.

## Resolution (grilling, user, 2026-12-08)

- **Location**: new sibling package `src/kevfit/` in this repo's `pyproject` with its own `kevfit` console script. `kevfit` may import `predict`; `predict` never imports `kevfit`.
- **Sources**: kevfit gets its own historical clients (Understat per-team npxG/PPDA/deep, football-data.co.uk pre-match odds with column fallbacks, shots, tz/placeholder fixes). It reuses only `CachedHttp`, `odds.devig` and `Aliases`/`normalize`. CLI clients are untouched. New team aliases go in the shared `aliases.toml`.
- **Raw cache**: plain files at `~/.predict/kevfit/raw/{understat|fdcouk}/{league}/{season}.{json|csv}`. Fetched once with no TTL; `kevfit fetch --refresh` re-downloads. Their content hashes make up the data snapshot hash.
- **Feature store**: one immutable Parquet file per snapshot, `~/.predict/kevfit/features/<snapshot>.parquet`. SQLite stays CLI-only.
- **Dataframes**: polars (`join_asof(..., allow_exact_matches=False)` for the "strictly before" rule). DC and Pi are numpy/scipy loops.
- **Extras**: `kevfit` (polars, pyarrow, scipy, lightgbm, optuna); `kev-mlx` (mlx, mlx-lm, kev pinned to `KEV_REF`; Mac-only); `modal` (modal). The base install is unchanged.
- **Modules**: `sources.fetch(league, season) -> raw path` → `matches.load(snapshot) -> Matches frame` (joined, one row per Match) → `features.build(matches) -> features frame` (Pi/DC/rolling/odds as internal seams; **the leakage tests target this interface**) → `state.records(features, split) -> Iterator[KevRecord]` (tier means, 512-token gate) → `baselines` (`dc_row`, `lgbm.fit/predict`) → `evaluate.score(predictions, split)`.
- **Vendored wrapper**: `vendor/kev/kev_modal.py` + `vendor/kev/NOTICE` (Apache) at the repo root, with `KEV_REF` pinned. Excluded from ruff and the wheel.
- **Tests**: `tests/kevfit/` with small fixture slices and no network. Leakage tests run on a synthetic 2-season league. `pytest.importorskip` skips them when the `kevfit` extra isn't installed.
- No new glossary terms, no ADR (easy to reverse).
