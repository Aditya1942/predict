# 05: Dixon-Coles features and DC Reference Row

Spec: `docs/superpowers/specs/2026-12-08-kev-finetune.md`.

**What to build:** The features frame gains per-league, per-date Dixon-Coles outputs (λ_home, λ_away, p_H/D/A, p_over_2_5), and a `dc` Run appears in the report.

**Blocked by:** 02 Runs, scoring and first report; 03 Rolling features and leakage harness

**Status:** done

- [x] Refit per league per match date on the prior 730 days with decay ξ=0.0019/day and mild L2 toward the league mean
- [x] Promoted team with no Matches = mean params of last season's relegated teams
- [x] Covered by the leakage tests
- [x] `dc` Run scored uncalibrated; its xG metrics score λ and are labelled "goals-model proxy"
- [x] Full rebuild runtime on the Mac recorded on this ticket

## Progress (2026-12-08)

- Built `kevfit.dc` (`fit`, `probabilities`, `features`), joined into `features.build` as `dc_lambda_home/away`, `dc_p_home/draw/away/over_2_5`; FEATURE_VERSION 3. `dc` Reference Row predictor + `experiments/dc.toml`.
- Values chosen in building: L2 = 1.0 on att/def (weighted log-likelihood units); ρ fitted alone after μ/home/att/def (two-stage), bounded ±0.2; score matrix to 10 goals; DC null when the 730-day window has < 30 Matches (only the very first dates of 2014/15).
- Tests: probabilities sum to 1, ρ = 0 is plain Poisson, strength order and home advantage recovered on simulated data, promoted team = relegated team's params, null before enough history; the synthetic leakage tests now cover DC.
- Real build: 21,589 × 48 in ~12 s (all 5 leagues, refit per date).
- Trial scoring on development 2024/25 (not saved as a Run): DC RPS 0.2012, Log-Loss 0.9864, O2.5 Brier 0.2436, λ-vs-xG RMSE 0.857, mean p_draw 0.247; market RPS 0.1945, Log-Loss 0.964, O2.5 Brier 0.2381.
