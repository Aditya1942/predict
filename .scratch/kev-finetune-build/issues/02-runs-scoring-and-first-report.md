# 02: Runs, scoring and first report

Spec: `docs/superpowers/specs/2026-12-08-kev-finetune.md`.

**What to build:** A Run declared in a committed experiment config produces per-split prediction files and a manifest; `kevfit report` scores every Run from those files and regenerates the committed results report. First Runs: uniform, climatology and de-vigged market Reference Rows.

**Blocked by:** 01 Historical fetch and Match join

**Status:** done (code); real Runs wait for the full Understat snapshot

- [x] Run config (kind, flags, seed) → Run directory with manifest (git SHA + dirty flag, snapshot hash, config hash, package versions, timestamps) and development/test prediction Parquet, one row per Match
- [x] Reusing a Run name is refused; test predictions are refused if they already exist (no override flag)
- [x] Metrics: Ranked Probability Score (H→D→A), 3-class Brier, Log-Loss; O2.5 Brier + Log-Loss; xG RMSE/MAE pooled and per side; each checked against hand-computed values
- [x] Uniform, climatology (train split) and market rows; market scored only on Matches with odds, n reported, all rows also shown on that subset
- [x] Report sections: main table, market subset, development table, per-league point estimates, draw-bias table, reliability tables (10 equal-width bins), manifest summary; tables only
- [x] Paired bootstrap helper (by Match, 2,000 resamples, seed 0, 95% percentile) deterministic under test

## Progress (2026-12-08)

- Built: `kevfit.splits`, `kevfit.metrics` (RPS, Brier, Log-Loss, binary, RMSE/MAE, paired bootstrap, reliability bins), `kevfit.evaluate` (per-Match losses, paired comparison), `kevfit.runs` (RunConfig from `experiments/<name>.toml`, RunStore: manifest, prediction Parquet, never-reuse + test-once + same-config/same-snapshot guards), `kevfit.reference` (uniform, climatology, market), `kevfit.report`; CLI `kevfit run <name>`, `kevfit predict <name> --split test`, `kevfit report`. `experiments/{uniform,climatology,market}.toml`. 14 new tests.
- Report: verdict line, then Test and Development sections (all Matches, Δ vs `lgbm-main` with CI when it exists, market subset, per-league RPS, draw bias, reliability), Runs table from manifests.
- **Don't create real Runs yet.** A Run is tied to the snapshot it was made on and test predictions are refused on a different snapshot, so Runs made before the Understat backfill would have to be thrown away. uniform/climatology refuse to run without train-season xG. A trial `market` Run on the partial snapshot (development RPS 0.1945, n = 1,752) was made and deleted.
