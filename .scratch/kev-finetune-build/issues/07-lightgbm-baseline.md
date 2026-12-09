# 07: LightGBM baseline

Spec: `docs/superpowers/specs/2026-12-08-kev-finetune.md`.

**What to build:** LightGBM Runs (main, no-market, no-DC) appear in the report, and every row shows its difference vs LightGBM main with a paired-bootstrap 95% CI.

**Blocked by:** 02 Runs, scoring and first report; 06 Kev State and JSONL

**Status:** done (code); real Runs wait for the Understat train seasons

- [x] Four models: `result` multiclass, `over_2_5` binary, home/away xG L2 regression on Understat xG
- [x] Inputs exactly the State fields with the same rounding, `league` categorical, nulls native
- [x] Optuna ~50 trials per target, fit on train, early stop + objective on development; seed 0, deterministic
- [x] Temperature on raw logits fit on calibration for `result` and `over_2_5`; raw and calibrated probs both stored
- [x] Ablation variants reuse main params
- [x] Re-running from the same snapshot + config gives identical predictions

## Progress

- `src/kevfit/lgbm.py`, `kind = "lgbm"` in `reference.PREDICTORS`; `experiments/lgbm-main.toml`, `lgbm-no-market.toml`, `lgbm-no-dc.toml` (`params_from = "lgbm-main"`: reuse tuned params, early-stop only).
- Inputs: `state.fields` (same rounding as the State) → matrix with `league` category code first; nulls NaN. Fit rows = Matches with Understat xG (same set as Kev records).
- Optuna TPE seed = Run seed, 50 trials, ≤2000 rounds, early stop 100 on development. One thread, `deterministic`, `force_row_wise`.
- Temperature: bounded scalar fit on calibration raw logits (result softmax, over sigmoid); raw and calibrated stored.
- Models: `~/.predict/kevfit/models/<run>/{meta.json,<target>.txt}`; `kevfit predict --split test` loads, never refits, refuses changed config hash or changed train/calibration inputs (`inputs_hash`).
- Tests: temperature recovery, matrix layout, determinism across two homes, save/load parity, test refusals, ablation param reuse.
- Setup: LightGBM needs `brew install libomp` on macOS (installed).
- Runtime estimate (14.5k rows, 1 thread): ~6 s / 500 multiclass rounds → ~15–20 min for full tuning.
