# Dixon-Coles + LightGBM baseline specification

Type: grilling
Status: resolved
Assignee: aditya
Blocked by: 05

## Question

What exactly is the baseline: Dixon-Coles alone (walk-forward, reuse bcompany?) and LightGBM on the same features as the Kev state (with odds?), with which targets (H/D/A multiclass, home/away xG regression, Over 2.5), which hyperparameter tuning on val, and how LightGBM's H/D/A probabilities are calibrated so the comparison with Kev is fair?

## Context from "Seasons, leagues and chronological split"

LightGBM trains on 2015/16–2022/23, is calibrated on 2023/24 (same season as Kev's temperature), tuned/early-stopped on 2024/25; no refit before test 2025/26. DC updates walk-forward per match date from 2014/15 warm-up.

## Context from "Feature definitions and point-in-time contract"

Feature set and DC config fixed in Feature definitions (DC refit per league per match date, 730d, ξ=0.0019, L2 toward league mean). LightGBM gets the same features; nulls native.

## Answer

Resolved with user, 2026-12-08 (grilling).

- **Dixon-Coles row**: reuses the per-league, per-date DC fit already computed as features (p_H/D/A, p_over2.5). No separate model, no calibration. For the xG metrics, λ_home and λ_away are scored against Understat xG and labelled "goals-model proxy".
- **LightGBM targets**: four models: `result` (3-class multiclass), `over_2_5` (binary), and `home_xg` and `away_xg` (L2 regression on Understat xG). No tier classifiers, so xG Tier ECE is reported for Kev only and LightGBM is compared on xG RMSE/MAE.
- **Inputs**: exactly the fields in the Kev state, with the same rounding: `league` as a categorical, the home/away blocks, `dixon_coles` and `market`. Nulls are left native. No names or dates. Ablations mirror Kev's (drop `market`, drop `dixon_coles`). There is no "with names" LightGBM ablation.
- **Tuning**: Optuna, about 50 trials per target. Each trial fits on train and early-stops on development. The objective is development Log-Loss (classifiers) or RMSE (regressors). Search space: num_leaves, learning_rate, min_data_in_leaf, feature_fraction, lambda_l2. Reusing development for tuning, ensemble weights and ablation picks is accepted; test stays untouched.
- **Calibration**: temperature scaling on raw logits, fit on calibration 2023/24. One T for `result` and one for `over_2_5`. No isotonic or Platt scaling, and nothing for the regressors.
- **Runtime**: runs on the Mac (CPU), seed 0, `deterministic=true`. One final fit per target with the best params. No refit before test. Ablation variants reuse the main variant's tuned params.
- **Reference rows**: no extra baselines (no Pi-only or Elo row). Uniform and de-vigged market are defined in Evaluation protocol.
