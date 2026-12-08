# Kevfit: fine-tune kev-4b for football — Design Spec

Vocabulary: see `GLOSSARY.md` (Match, Match Result, xG, npxG, PPDA, Deep Share, Pi-rating, Point-in-time, State, xG Tier, Ranked Probability Score, Reference Row, Run). Decision trail: `.scratch/kev-finetune/map.md` and its tickets. ADR 0001 (stats model sets probabilities) is unchanged.

## Purpose

An **offline experiment**: does a fine-tuned kev-4b (`jaredpalmer/kev`) forecast the Match Result, Total Goals 2.5 and team xG of top-5 league Matches better than a Dixon-Coles + LightGBM baseline? Output: a reproducible train/eval pipeline and a committed results report. If Kev wins (definition below), integrating it into the `predict` CLI is revisited as a separate effort.

## Scope

- **In:** historical data fetch (Understat + football-data.co.uk), Point-in-time features, Kev JSONL, kev-4b fine-tune on Modal, temperature calibration, MLX test scoring on the Mac, Dixon-Coles and LightGBM baselines, zero-shot Kev, ablations, Kev + LightGBM ensemble, results report.
- **Out:** CLI integration / superseding ADR 0001; kev-9b/27b; unstructured context (injuries, managers, news); xT/VAEP/event data; cup/UCL fixtures; serving (`kev.serve`, Modal endpoints, TypeSafe client).

## Code layout

- New sibling package `src/kevfit/` in this repo's `pyproject`, console script `kevfit`. `kevfit` may import `predict`; `predict` never imports `kevfit`. Wheel packages both; base install unchanged.
- Reused from `predict`: `CachedHttp`, `odds.devig`, `Aliases`/`normalize`. New team aliases go in the shared `src/predict/data/aliases.toml`. CLI source clients are untouched.
- Optional extras: `kevfit` (polars, pyarrow, scipy, lightgbm, optuna); `kev-mlx` (mlx, mlx-lm, kev pinned to `KEV_REF`; Mac only); `modal` (modal).
- Vendored wrapper: `vendor/kev/kev_modal.py` + `vendor/kev/NOTICE` (Apache) at repo root, `KEV_REF` pinned; excluded from ruff and the wheel.
- `SohanGajjar/bcompany` has no LICENSE: its ideas (football-data downloader, walk-forward DC, devig) are rewritten, never copied.
- Modules (each a narrow interface):
  1. `sources.fetch(league, season) -> raw path`
  2. `matches.load(snapshot) -> Matches frame` (joined, one row per Match)
  3. `features.build(matches) -> features frame` — Pi / DC / rolling / odds as internal seams; **the leakage tests target this interface**
  4. `state.records(features, split) -> Iterator[KevRecord]` (tier means, 512-token gate)
  5. `baselines` (`dc_row`, `lgbm.fit/predict`)
  6. `evaluate.score(predictions, split)`; `report`
- Dataframes: polars (`join_asof(..., allow_exact_matches=False)` enforces "strictly before"). DC and Pi are numpy/scipy loops.

## Commands

Derived from the decisions; flags are minimal.

- `kevfit fetch [--refresh]` — download raw Understat + football-data files (no TTL; `--refresh` re-downloads).
- `kevfit build` — Matches → features Parquet → `train/calibration/development.jsonl` + test JSONL for the current snapshot.
- `kevfit run <name>` — execute `experiments/<name>.toml` (LightGBM / DC / market / uniform / climatology locally; Kev via the vendored Modal wrapper); writes development predictions.
- `kevfit predict <name> --split test` — test predictions, once (refuses if they exist). Kev test is scored locally via MLX.
- `kevfit report` — regenerate `docs/kevfit-results.md` from prediction files.
- `kevfit kev-score <name> --split development|test` — local MLX scoring of a Kev Run: development = 200-record drift check vs the Modal rows; test = the single test scoring (needs a passed drift check). Added in build: `kev.benchmark --data` scores within kev's 384-token context and would skip kevfit States.
- `kevfit build --variant main|no-market|no-dc|names` — JSONL variants for the Kev ablations.
- Experiment TOML keys beyond `kind`/`seed`: `market`, `dixon_coles`, `names` (State variant), `ablation_of` (report's ablation table), `params_from` + `trials` + `max_rounds` (LightGBM), `run_dir` + `rows` + `checkpoint` (Kev), `kev` + `lgbm` (ensemble).

## Data

### Sources

- **Understat**: one `getLeagueData` call per league-season (60 calls, 2014/15–2025/26 × 5 leagues) → `teams[*].history[*]`: xG/xGA, npxG/npxGA, PPDA (att/def), deep/deep_allowed, h_a, date. Own historical client. Fixes: pre-2020/21 kickoffs are not UTC (take kickoff from football-data); placeholder rows (both PPDA = 0, e.g. Kiel–Bochum 2025-02-09) are excluded from PPDA. League games only. No per-match shots (would need ~21k page requests).
- **football-data.co.uk**: one CSV per league-season: results, shots, pre-match odds. Column fallbacks: pre-match 1X2 and O/U 2.5 from `BbAv*` up to 2018/19, `Avg*` after. Closing odds are not used as features.
- **Join**: on (league, season, home, away) with shared aliases (plus the QPR fix) → ~100%. Kickoff date comes from football-data.

### Storage

- Raw files: `~/.predict/kevfit/raw/{understat|fdcouk}/{league}/{season}.{json|csv}`, fetched once.
- **Data snapshot hash** = hash of the raw files' content hashes.
- Feature store: one immutable `~/.predict/kevfit/features/<snapshot>.parquet` per snapshot. SQLite stays CLI-only.

### Leagues, seasons, splits

Top-5 (EPL, La Liga, Bundesliga, Serie A, Ligue 1) pooled into one model; `league` is a State field. Season label comes from the football-data file.

| Split | Seasons | Use |
|---|---|---|
| warm-up | 2014/15 | no records; seeds ratings and rolling windows |
| train | 2015/16–2022/23 | Kev fine-tune, LightGBM fit, xG Tier means (~14.5k records) |
| calibration | 2023/24 | Kev temperature(s), LightGBM temperature |
| development | 2024/25 | LightGBM tuning/early stop, ensemble weights, ablation and temperature choices, drift check |
| test | 2025/26 (~1,826 Matches) | scored once, frozen |

- 2026/27 (in progress) is excluded.
- No refit: Kev and LightGBM train once on train. DC and Pi update walk-forward as features.
- All Matches kept (early-season, promoted teams, Ligue 1 2019/20's 279 played Matches). No `no_crowd` flag.
- A league-season with no Understat data yields no records; its football-data results still feed DC/Pi warm-up.
- **Open data check:** re-verify Understat Serie A 2014/15 and Ligue 1 2014/15–2016/17 (site was down for maintenance) and rerun the 60-season join before the first real build.

## Features (Point-in-time contract)

Every feature for a Match uses only Matches with **date strictly before** this Match's date (same-day earlier games excluded).

- **Rolling windows** 5 and 10: simple mean over the team's own last N league Matches, any venue, carried across season boundaries, each with its count `n`. Metrics: npxG, npxGA, goals for, goals against. No venue splits (home advantage lives in DC/Pi).
- **Deep Share**: Σdeep / Σ(deep + deep_allowed) over the 10-Match window. (Not called Field Tilt.)
- **PPDA**: ratio of sums over the window, own and allowed; placeholder rows excluded.
- **Rest days**: days since the team's last league Match, capped at 14.
- **Pi-rating**: fixed params λ=0.035, γ=0.7, b=10, c=3; per league, init 0 at 2014/15, updated after every Match. Promoted team starts at the mean end-of-season rating of the relegated teams. No Elo.
- **Dixon-Coles**: refit per league per match date on the prior 730 days, time decay ξ=0.0019/day, mild L2 toward the league mean. Promoted team with no Matches = mean params of last season's relegated teams. Outputs λ_home, λ_away, p_H/D/A, p_over_2_5.
- **Market**: pre-match 1X2 and O/U 2.5, proportional de-vig; missing → null.
- **Missing history**: explicit null + window `n`; no imputation, no extra flag.
- **Leakage tests** (on `features.build`, synthetic 2-season league, no network): (1) truncation — features on full history equal features on history cut at the Match date, for sampled Matches; (2) perturbation — randomising future results leaves features unchanged. Cover DC, Pi, rolling, odds.

## Kev record

One record per Match, four questions. Schema per kev: `state`, `questions`, `label` (score labels 0-based).

- `result` (choice): `home` / `draw` / `away` — "Home team wins after 90 minutes plus stoppage time" / "Level after 90 minutes plus stoppage time" / "Away team wins after 90 minutes plus stoppage time". Instructions: "Predict the full-time result of this football match from the pre-match state."
- `home_xg`, `away_xg` (score): 5 xG Tiers <0.75 / 0.75–1.25 / 1.25–1.75 / 1.75–2.5 / ≥2.5, boundaries stated in the criteria. Target = Understat team xG **including** penalties.
- `over_2_5` (noul): label = total goals ≥ 3, hard true/false.
- **Continuous xG** = Σ p_k · m_k, m_k = mean xG within tier k on train. Spec of the build reports train tier frequencies and m_k.
- **State**: dict rendered by kev's `render`; fixed key order `league, home{…}, away{…}, dixon_coles{…}, market{…}`; missing → `None`. No team names, dates or seasons (pretraining-memory leakage).
  - Rounding: probabilities, xG/goal rates, Deep Share, Pi, λ to 2 dp; PPDA 1 dp; `n_*`, `rest_days` integers. LightGBM gets the same rounded values.
- **Length gate**: `--max_state 512`. The builder renders every record with kev `render` + the Qwen3.5-4B-Base tokenizer and **fails the build** if any exceeds 512; reports max and p99 (measured ≈ 475; ≈ 490 with names).
- Files: `train.jsonl`, `calibration.jsonl`, `development.jsonl`; test JSONL scored separately via `kev.benchmark --data`.

## Training (Kev)

- **Compute**: one Modal account on free Starter credits (~$30/month ≈ 7 H100-h). The Mac (M2, 24 GB) does data, baselines and MLX scoring; local training was measured at ~60 s/record and rejected.
- **Wrapper**: vendored `kev_modal.py`, patched to pass `--max_state 512`, `--shared_prefix`, perturbation flags, `--max_steps`.
- **Recipe**: `--init_from jaredpalmer/kev-4b` (rank-16 LoRA + head on Qwen3.5-4B-Base) with its settings: lr 2e-5, batch 2, accum 4, checkpointing 1, fp32 weights, H100; 1 epoch; seed 0; no lr sweep. Replay 0, regression 0. Perturbations off (`p_none`, `p_distract`, `p_none_distract`, `p_none_pair` = 0). Plain CE.
- **Shared prefix**: `--shared_prefix 1` only if a 16-record parity test (loss/logits vs 0) passes. No `--length_sort`.
- **Smoke run first**: ~300 steps on the real train file → parity test + H100 throughput → project the full epoch vs the monthly budget. Main run timeout = projection + 30%.
- **Over-budget fallback order**: shared prefix → chain months on the same account via `--init_from` (optimizer/OneCycle restart) → drop oldest train seasons → kev-0.8b.
- **Temperature**: kev's global T (fit on calibration) stays in the checkpoint; additionally fit 4 per-question temperatures on calibration outside kev. The one with better development Log-Loss is used for test.
- **Zero-shot**: the wrapper's built-in baseline (kev-4b, T fit on calibration, scored on development; test via MLX).
- **Checkpoints**: final LoRA + head only (~0.16 GB) on the Modal volume, pulled to `/Volumes/KINGSTON/kev-lab/runs/<name>`. No intermediate snapshots.
- **Test scoring**: locally via MLX on the Mac, with the chosen temperature.
- **MLX vs Modal drift check**: 200 development records; pass if max |Δp| ≤ 0.02 per option and mean |Δp| ≤ 0.005. Fail → debug, no test scoring.

## Baselines

- **Dixon-Coles row**: the feature pipeline's per-league, per-date DC probabilities, uncalibrated. Its xG metrics score λ_home/λ_away against Understat xG, labelled "goals-model proxy".
- **LightGBM**: four models — `result` (multiclass), `over_2_5` (binary), `home_xg` and `away_xg` (L2 regression on Understat xG). No tier classifiers.
  - Inputs: exactly the State fields with the same rounding; `league` categorical; nulls native; no names/dates.
  - Tuning: Optuna ~50 trials per target, fit on train, early stop on development; objective development Log-Loss / RMSE. Space: num_leaves, learning_rate, min_data_in_leaf, feature_fraction, lambda_l2.
  - Calibration: temperature on raw logits, fit on calibration; one T for `result`, one for `over_2_5`; none for regressors.
  - Runtime: Mac CPU, seed 0, `deterministic=true`; one final fit per target with best params; no refit before test.
  - Ablations (no `market`, no `dixon_coles`) reuse the main params.
- No other baselines (no Pi-only, no Elo).

## Evaluation

### Metrics

- `result`: **Ranked Probability Score** (headline; order H→D→A, Σ_{k=1..2}(cumF−cumO)²/2, mean over Matches), Brier (sum over 3 classes, 0–2), Log-Loss (natural log).
- `over_2_5`: Brier, Log-Loss.
- xG: RMSE and MAE on continuous xG, home/away pooled and split.
- xG Tier ECE (Kev only): classwise, 10 equal-width bins, averaged over 5 tiers × 2 sides.
- **CIs**: paired bootstrap by Match on test, 2,000 resamples, seed 0, 95% percentile, on the difference vs LightGBM (main).

### Reference Rows

uniform (1/3; 0.5 for O2.5; xG = train mean), climatology (train frequencies / mean xG), de-vigged market, Dixon-Coles, LightGBM, zero-shot Kev, fine-tuned Kev, Kev + LightGBM ensemble. Market is scored only on Matches with odds; that n is reported and all rows are also shown on that subset.

### Ablations

Kev, one factor vs main, run in this order as Modal budget allows: no-`market`, 2 epochs, with names, no-`dixon_coles`, `ord_w` = 0.5 for xG tiers. LightGBM: no-`market`, no-`dixon_coles`. Choices are made on development; every variant is also scored on test, reported only, never selected on.

### Ensemble

Linear pool p = w·Kev + (1−w)·LightGBM of calibrated outputs; one w per question (`result`, `over_2_5`) on grid 0..1 step 0.05 by development Log-Loss; xG same form on continuous xG, w by development RMSE.

### "Kev wins"

Fine-tuned Kev (main) beats LightGBM (main) on test `result` RPS with the 95% paired-bootstrap CI of the difference excluding 0, **and** its point estimates are not worse on `result` Log-Loss and `over_2_5` Brier. Beating the market is not required; the ensemble beating LightGBM does not count. Only a win triggers revisiting CLI integration / ADR 0001.

## Runs and reproducibility

- A **Run** is declared by a committed `experiments/<name>.toml` (kind, ablation flags, seed, epochs, LightGBM params ref). Names are immutable (`kev-football-v1`, `kev-football-v1-no-market`, `lgbm-main`, `dc`, `market`, …); reusing a name is refused.
- Run dir `~/.predict/kevfit/runs/<name>/`:
  - `manifest.json`: git SHA + dirty flag, data snapshot hash, `KEV_REF`, config hash, package versions, checkpoint path + sha256, chosen temperature(s), timestamps (incl. test-scoring time).
  - `predictions/{development,test}.parquet`: one row per Match — `match_id`, league, season, kickoff, raw and calibrated p_H/p_D/p_A, p_over, 5 tier probs × 2 sides (Kev only), continuous home/away xG.
  - `metrics.json`; `errors.jsonl` (top 100 test Matches by Log-Loss with State, probs, outcome; not committed).
- Scoring reads only prediction files, never a model: the report recomputes without GPU.
- **Test once, enforced**: `kevfit predict --split test` refuses if `predictions/test.parquet` exists. No override flag.
- No MLflow/W&B; filesystem + git.
- **Reproducibility bar**: data, features, DC, LightGBM and evaluation are bitwise reproducible from snapshot + config (test: rebuilding features gives the same Parquet hash). Kev GPU training is not bitwise; same checkpoint → same predictions within the drift tolerance.

## Report

`kevfit report` regenerates the committed `docs/kevfit-results.md` (style of `docs/backtest-2025.md`):

1. Test main table: Reference Rows × all metrics, Δ vs LightGBM with 95% CI.
2. Market-subset table + n.
3. Ablation table (Kev + LightGBM variants; test reported only).
4. Development table.
5. Per-league breakdown, point estimates only.
6. "Kev wins" verdict + MLX drift-check result.
7. Draw-bias table: mean p_D vs observed draw rate, per Run × league.
8. Reliability tables (10 equal-width bins: mean prediction, observed frequency, n) for `result` per class, `over_2_5`, xG Tiers.
9. Manifest summary per Run.

Tables only, no plots.

## Testing

`tests/kevfit/` with small fixture slices, no network; `pytest.importorskip` when the `kevfit` extra is missing. Must cover: leakage (truncation + perturbation) on `features.build`; source parsing incl. column fallbacks, tz and placeholder fixes; join coverage on fixtures; State length gate; metric definitions against hand-computed values; bootstrap determinism (seed 0); test-once guard; feature Parquet hash reproducibility.

## Build order

1. Re-verify Understat gaps; `fetch` + `matches.load` + join report.
2. `features.build` + leakage tests.
3. `state.records` + JSONL + length gate.
4. Reference Rows: uniform, climatology, market, DC; `evaluate` + `report` skeleton.
5. LightGBM (tune, calibrate) → first real baseline numbers on development.
6. Kev: vendored wrapper, smoke run, budget projection, main run, zero-shot, drift check.
7. Ensemble, ablations as budget allows, single test scoring, final report.
