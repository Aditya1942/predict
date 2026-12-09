# Evaluation protocol, ablations and success criteria

Type: grilling
Status: resolved
Assignee: aditya
Blocked by: 06, 08

## Question

On the test split: metric definitions (RPS, Brier, Log-Loss for H/D/A; Brier/log-loss for Over 2.5; xG RMSE/MAE + ECE for tiers), confidence intervals (bootstrap by Match?), reference rows (uniform, bookmaker de-vigged, DC, LightGBM, zero-shot Kev, fine-tuned Kev, ensemble), the ablation matrix (team names, DC priors, odds, 1 vs 2 epochs), how the Kev + LightGBM ensemble is fit on val, and what result counts as "Kev wins" (the bar for revisiting CLI integration).

## Context from "Seasons, leagues and chronological split"

Test = 2025/26 (~1,826 Matches), scored frozen. Ensemble weights and ablation choices are fit on development 2024/25; calibration 2023/24 is used only for temperature / LightGBM calibration.

## Context from "State JSON schema and question design"

Questions: `result`, `home_xg`/`away_xg` (5 xG Tiers; continuous xG = Σ p_k·m_k, train in-tier means), `over_2_5` (goals ≥ 3). xG target = Understat xG incl. pens. Ablations: names added; `market` block dropped; `dixon_coles` block dropped.

## Context from "Training configuration"

Decide here: whether an `ord_w` > 0 ablation is run for the xG tiers; the MLX vs Modal drift tolerance on the 200-record development spot check; and the temperature choice rule (global vs per-question, picked by development Log-Loss). The zero-shot baseline comes from the training wrapper on development; test is scored once via MLX locally.

## Context from "Dixon-Coles + LightGBM baseline specification"

The DC row uses the feature-pipeline DC probabilities, uncalibrated; its xG metrics score λ as a goals-model proxy. LightGBM has 4 models (multiclass `result`, binary `over_2_5`, L2 regressors for home and away xG), temperature-calibrated on 2023/24 and tuned with Optuna on development. It has no tier probabilities, so tier ECE is Kev-only. LightGBM ablations: no `market`, no `dixon_coles`, using the main variant's params.

## Answer

Resolved with user, 2026-12-08 (grilling).

- **Metrics**: `result`: Ranked Probability Score (headline; ordered H→D→A, Σ_{k=1..2}(cumF−cumO)²/2, mean over Matches), Brier (sum over 3 classes, 0–2), Log-Loss (natural log). `over_2_5`: Brier + Log-Loss. xG: RMSE + MAE on continuous xG, home/away pooled and split. xG Tier ECE (Kev only): classwise, 10 equal-width bins, averaged over 5 tiers × 2 sides.
- **CIs**: paired bootstrap by Match on test, 2,000 resamples, seed 0, 95% percentile, reported on the difference vs LightGBM (main).
- **Reference rows**: uniform (1/3; 0.5 for O2.5; xG = train mean), climatology (train-split frequencies / mean xG), de-vigged market, DC, LightGBM, zero-shot Kev, fine-tuned Kev, Kev + LightGBM ensemble. Market scored only on Matches with odds; n reported and all other rows also shown on that subset.
- **Kev ablations** (one factor vs main, run in this order as Modal budget allows): no-`market`, 2 epochs, with names, no-`dixon_coles`, `ord_w` = 0.5 for xG tiers. Choices made on development; every run variant also scored on test, reported only, never selected on.
- **Ensemble**: linear pool p = w·Kev + (1−w)·LightGBM of calibrated outputs; one w per question (`result`, `over_2_5`) on grid 0..1 step 0.05 by development Log-Loss; xG same form on continuous xG, w by development RMSE.
- **"Kev wins"** (trigger to revisit CLI / ADR 0001): fine-tuned Kev (main) beats LightGBM (main) on test `result` RPS with the 95% paired-bootstrap CI of the difference excluding 0, AND point estimate not worse on `result` Log-Loss and `over_2_5` Brier. Beating market not required; ensemble beating LightGBM does not count.
- **MLX vs Modal drift**: 200 development records; pass if max |Δp| ≤ 0.02 per option and mean |Δp| ≤ 0.005. Fail → debug, no test scoring.
- **Temperature**: global vs per-question picked by development Log-Loss (as in Training configuration).
- Glossary: added **Ranked Probability Score**, **Reference Row**.
