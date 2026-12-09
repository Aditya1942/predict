# Map: Fine-tune kev-4b for football H/D/A + xG prediction

Label: wayfinder:map

## Destination

> **Redrawn 2026-12-08 (user): training and fine-tuning dropped completely.** The fine-tune spec below is abandoned; its build was reverted ([Revert the kevfit build](issues/13-revert-kevfit-build.md)). New destination pending: how zero-shot Kev fits into `predict` (see [Report: what is built and where Kev fits without fine-tuning](issues/14-report-kev-without-finetune.md) §4).

~~Original:~~

An implementation spec (`docs/superpowers/specs/<date>-kev-finetune.md`) for an **offline** train/eval pipeline in this repo: point-in-time features from Understat + football-data.co.uk → Kev JSONL → kev-4b fine-tune on local MLX → temperature calibration → benchmark vs Dixon-Coles + LightGBM (RPS, Brier, Log-Loss, xG RMSE). Every decision locked, ready to slice into build tickets (`/to-tickets`).

Spec written 2026-12-08: [docs/superpowers/specs/2026-12-08-kev-finetune.md](../../docs/superpowers/specs/2026-12-08-kev-finetune.md).

## Notes

- Domain: football forecasting; terms per `GLOSSARY.md` (Match, Market, Match Result, xG vs Projected Goals, Line, Result). New terms (npxG, deep share, PPDA, Pi-rating, xG tier, State) get added to the glossary by the spec.
- Source brief: `docs/Research Document_ Fine-Tuning System One Decision Models (Kev _ Jev) for Football Match & Expected Goals Prediction.md`. Treat its Kev/Qwen claims as unverified until "Kev reality check" resolves.
- Standing decisions from charting (user, 2026-12-08):
  - Offline experiment only. ADR 0001 (stats model sets probabilities) stays; CLI integration is out of scope until Kev beats the baseline.
  - Data: Understat (xG/npxG/PPDA, top-5 from 2014/15) + football-data.co.uk (results, shots, odds). User's dataset repo `SohanGajjar/bcompany` has no data committed, but its `ml/predictor/` code (football-data downloader, walk-forward Dixon-Coles, Elo, devig) is reusable; cloned at `/tmp/bcompany-clone/bcompany`.
  - Bookmaker odds (de-vigged) are a **feature** in the state, and also reported as a reference benchmark. Ablation without odds required.
  - Training was to run locally on MLX (Apple M2, 24 GB RAM, ~14 GB free disk) — replaced: training on Modal free credits; see "Training compute venue".
  - bcompany has no LICENSE: rewrite its ideas, don't copy code (confirm with owner if copying is wanted).
  - Direction (user, 2026-12-08): **fine-tuned Kev stays the main target**; Dixon-Coles + LightGBM is the baseline to beat. The classic-core alternative (DC + Pi-ratings + LightGBM as predictor, zero-shot Kev for news) was offered and declined.
  - In scope extras: zero-shot kev-4b eval, ablations (team names, DC priors, odds, 1 vs 2 epochs), Kev + LightGBM ensemble fit on val.
- Tracker: local markdown (`.scratch/kev-finetune/`). Strict rule for every feature: computed only from Matches with kickoff < this Match's kickoff.
- Skills: grilling sessions should keep `GLOSSARY.md` in sync; use `codebase-design` when deciding module layout.

## Decisions so far

<!-- one line per resolved ticket -->
- [Kev reality check](issues/01-kev-reality-check.md): Kev real; `label` schema, 384-token state cap, train/calibration/development files, one global temperature; MLX serving-only; 4B on M2 measured at ~60 s/record (~14 days/epoch), so training goes off-Mac (see Training compute venue).
- [Understat coverage](issues/02-understat-coverage.md): 60 league-season calls give npxG/PPDA/deep per team-match 2014–25; Field Tilt only as `deep_share` proxy; league games only; tz + placeholder fixes needed.
- [Training compute venue](issues/10-training-compute.md): kev-4b trains on one Modal free-credit account; the Mac does data, baseline and MLX eval; M2 measured at ~60 s/record.
- [Odds join + bcompany reuse audit](issues/03-odds-join-and-reuse.md): pre-match odds all seasons, closing O/U 2019/20+; ~100% join on (league, season, teams); rewrite bcompany models, refit per match date.
- [Seasons, leagues and chronological split](issues/04-split-and-warmup.md): top-5 pooled; 2014/15 warm-up, train 15/16–22/23, calibration 23/24, development 24/25, test 25/26; no refit; keep all Matches incl. early-season, promoted.
- [Feature definitions and point-in-time contract](issues/05-feature-definitions.md): rolling 5/10 (carry-over, `n`), deep_share, PPDA ratio-of-sums, league rest days, fixed-param Pi, per-date DC, pre-match de-vigged odds; strict date < cutoff + truncation/perturbation leakage tests.
- [State JSON schema and question design](issues/06-state-and-questions.md): one record/Match with result/home_xg/away_xg/over_2_5; 5 fixed xG Tiers → xG via train in-tier means; nested readable state, no names/dates; de-vigged odds block; max_state 512 with build-time length gate.
- [Training configuration](issues/07-training-config.md): vendored, patched kev_modal (max_state 512); kev-4b delta with its recipe, 1 epoch, no replay/perturbations, plain CE; shared prefix if parity passes; smoke run → budget projection → fallback ladder; global + per-question temperature; test via local MLX.
- [Dixon-Coles + LightGBM baseline specification](issues/08-baseline-spec.md): DC row = feature-pipeline probs (λ as xG proxy); LightGBM 4 models (H/D/A, O2.5, home/away xG regression) on the same state fields, Optuna tuned on development, temperature-calibrated on 2023/24; no extra baselines.
- [Evaluation protocol, ablations and success criteria](issues/09-evaluation-protocol.md): RPS headline + Brier/Log-Loss/xG RMSE/tier ECE; paired bootstrap vs LightGBM; 8 reference rows; 5 ordered Kev ablations; per-question linear-pool ensemble on development; Kev wins = test RPS CI beats LightGBM, no worse elsewhere; MLX drift ≤0.02 max.
- [Code layout, dependencies and data storage](issues/11-code-layout-and-storage.md): sibling `src/kevfit/` package (imports `predict`, never the reverse) with own historical clients reusing CachedHttp/devig/aliases; raw files + per-snapshot Parquet under `~/.predict/kevfit/`; polars; extras `kevfit`/`kev-mlx`/`modal`; `features.build` is the leakage seam; `vendor/kev/kev_modal.py`.
- [Results report, error analysis and run tracking](issues/12-report-and-reproducibility.md): immutable named Runs from committed `experiments/<name>.toml` + manifest; per-split prediction Parquet under `~/.predict/kevfit/runs/<name>/`; test predicted once (enforced); generated `docs/kevfit-results.md` with CI, ablation, per-league, draw-bias and reliability tables; no tracking service.
- [Revert the kevfit build](issues/13-revert-kevfit-build.md): all build work archived on local branch `archive/kevfit-build`; `main` back to `origin/main`; 1 GB data at `~/.predict/kevfit/` kept.
- [Report: what is built and where Kev fits without fine-tuning](issues/14-report-kev-without-finetune.md): Jev already used zero-shot for news; best fit = local kev-4b as drop-in for Jev, then more news questions, shadow 1X2, temperature-only calibration.
- [Local Kev replaces Jev, weights on the SSD](issues/15-local-kev-replaces-jev.md): kev-4b on MLX via `scripts/kev-serve.sh`, weights `/Volumes/KINGSTON/kev/hf`, venv internal (exFAT); `KEV_URL`/`KEV_MODEL` replace TypeSafe; ~2 s/request warm.

## Not yet specified


- Zero-shot Kev quality on News Factors: mushy on trivial absences; compare vs Jev answers in saved Predictions or tighten level wording.
- Remaining fits from report §4: extra news questions, shadow 1X2, temperature-only calibration.

## Out of scope

- Training / fine-tuning Kev, the offline train-eval pipeline, LightGBM baseline, Modal (user, 2026-12-08). Build tracker `.scratch/kev-finetune-build/` is dead. Understat backfill re-check dropped with it.

- Integrating Kev into the `predict` CLI or superseding ADR 0001 (offline experiment only).
- kev-9b / kev-27b scale-up.
- Unstructured context in the state (injuries, manager changes, news): no point-in-time historical source.
- xT / VAEP / event-level features (no event data in Understat).
- Cup/UCL fixture source for rest days: rest days are league-only by decision ([Feature definitions and point-in-time contract](issues/05-feature-definitions.md)).
- Serving (`kev.serve`, Modal, TypeSafe client).
