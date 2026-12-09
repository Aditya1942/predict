# Results report, error analysis and run tracking

Type: grilling
Status: resolved
Assignee: aditya
Blocked by: 09

## Question

What the pipeline outputs after a run: the results-table format and where it lives in `docs/` (rows × metrics × splits, CIs, per-league breakdown?), the error-analysis artefacts (`errors.jsonl` from kev, draw-bias check, reliability diagrams for `result`/`over_2_5`/xG Tiers), and how runs are made reproducible (config file per run, seeds, data snapshot hash, `KEV_REF`, LightGBM params, immutable run names).

## Context from "Evaluation protocol, ablations and success criteria"

Metrics, Reference Rows, paired bootstrap vs LightGBM, ablation order and the "Kev wins" bar are fixed there. Test is scored once; development drives all choices.

## Context from "Code layout, dependencies and data storage"

Data lives under `~/.predict/kevfit/` (`raw/`, `features/<snapshot>.parquet`). The snapshot hash comes from the raw files' content hashes. Run outputs should sit alongside under the same root unless this ticket decides otherwise.

## Resolution (grilling, user, 2026-12-08)

- **Run** (glossary term added): one named predictor variant (e.g. `kev-football-v1`, `kev-football-v1-no-market`, `lgbm-main`, `dc`, `market`) with its development + test predictions. Name immutable; re-running under an existing name is refused.
- **Config**: each Run declared by a committed TOML `experiments/<name>.toml` (kind, ablation flags, seed, epochs, LightGBM params ref). Execution writes `manifest.json`: git SHA + dirty flag, data snapshot hash, `KEV_REF`, config hash, package versions, checkpoint path + sha256, chosen temperature(s), timestamps.
- **Location**: `~/.predict/kevfit/runs/<name>/` holds `manifest.json`, `predictions/{development,test}.parquet`, `metrics.json`, `errors.jsonl`. Kev checkpoints stay at `/Volumes/KINGSTON/kev-lab/runs/<name>`, referenced by path + hash.
- **Predictions**: one Parquet per split, one row per Match: `match_id`, league, season, kickoff, raw (pre-temperature) and calibrated p_H/p_D/p_A, p_over, 5 tier probs × 2 sides (Kev only), continuous home/away xG. Scoring reads only these files, never a model, so the report recomputes without GPU.
- **Test once, enforced**: `kevfit predict --split test` refuses if `predictions/test.parquet` exists; manifest records test-scoring time. No override flag.
- **Report**: `kevfit report` regenerates committed `docs/kevfit-results.md` (style of `docs/backtest-2025.md`): (a) test main table, 8 Reference Rows × all metrics, Δ vs LightGBM + 95% CI; (b) market subset + n; (c) ablation table (Kev + LightGBM variants; test reported only); (d) development table; (e) per-league breakdown, point estimates only; (f) "Kev wins" verdict + MLX drift result; (g) manifest summary per Run.
- **Error analysis**: in the report, draw-bias table (mean p_D vs observed D rate, per Run × league) and reliability tables (10 equal-width bins: mean pred, observed freq, n) for `result` per class, `over_2_5`, xG Tiers. Per-Run `errors.jsonl`: top 100 test Matches by Log-Loss with state, probs, outcome; not committed. No plots, no matplotlib.
- **Tracking**: no MLflow/W&B; filesystem + git only.
- **Reproducibility bar**: data, features, DC, LightGBM, eval bitwise-reproducible from snapshot + config (test: rebuilding features yields the same Parquet hash). Kev GPU training not bitwise; reproducibility = same checkpoint → same predictions within the drift tolerance.
