# 10: Ensemble, ablations and verdict

Spec: `docs/superpowers/specs/2026-12-08-kev-finetune.md`.

**What to build:** The report gains the Kev + LightGBM ensemble row, the ablation table and the "Kev wins" verdict line.

**Blocked by:** 07 LightGBM baseline; 09 Kev main run, zero-shot and MLX scoring

**Status:** code ready (ensemble, ablation table, verdict); Kev ablation runs wait for 09

- [x] Linear pool of calibrated outputs; one weight per question on grid 0..1 step 0.05 by development Log-Loss (xG by RMSE)
- [ ] Kev ablations in order as budget allows: no-market, 2 epochs, with names, no-DC, `ord_w` = 0.5; each a separate immutable Run; skipped ones listed
- [ ] Ablation choices made on development only
- [x] Verdict: Kev main beats LightGBM main on `result` RPS with CI excluding 0 and is not worse on `result` Log-Loss and `over_2_5` Brier

## Progress

- `src/kevfit/ensemble.py`, `kind = "ensemble"`, `experiments/kev-lgbm-ensemble.toml`: weights on grid 0..1 step 0.05 from the two Runs' development predictions (result / over by Log-Loss, xG pooled by RMSE), stored in `models/<run>/meta.json`, reused for test.
- Report "Ablations" table: any Run with `ablation_of = "<run>"` in its TOML vs that Run (Δ + 95% CI), per split. LightGBM ablation TOMLs carry it.
- Kev ablation TOMLs: add when budget allows, e.g. `kev-football-v1-no-market` (`kind = "kev"`, `market = false`, `ablation_of = "kev-football-v1"`, own `run_dir`), trained on `kevfit build --variant no-market` data. Order: no-market, 2 epochs (`--epochs 2`), names (`--variant names`), no-dc, `--ord-w 0.5`.
