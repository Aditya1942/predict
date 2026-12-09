# 09: Kev main run, zero-shot and MLX scoring

Spec: `docs/superpowers/specs/2026-12-08-kev-finetune.md`.

**What to build:** The main fine-tune (`kev-football-v1`) and the zero-shot row produce development predictions; Kev is scored locally via MLX, drift vs Modal checked, and Kev rows appear in the report.

**Blocked by:** 02 Runs, scoring and first report; 08 Kev wrapper and smoke run

**Status:** code ready; runs wait for 08

- [ ] Main run: 1 epoch within the projected timeout; final LoRA + head pulled to the external drive; path + sha256 in the manifest
- [ ] Global T (kev) and 4 per-question temperatures fit on calibration; the one with better development Log-Loss recorded as chosen
- [ ] Zero-shot kev-4b Run with T fit on calibration
- [ ] Continuous xG = Σ p_k · m_k from train tier means; xG Tier ECE reported for Kev rows
- [ ] MLX vs Modal drift on 200 development records: max |Δp| ≤ 0.02, mean ≤ 0.005; failure blocks test scoring
- [ ] `errors.jsonl` of worst Matches by Log-Loss written to the Run directory

## Progress (code, no GPU yet)

- `src/kevfit/kevmodel.py`, `kind = "kev"`: reads kev `rows.json` (raw logits, keys re-ordered to canonical), fits kev-style global T (pooled micro NLL) and 4 per-question T on calibration, picks by pooled development Log-Loss; continuous xG = Σ p_k m_k from train tier means; stores `~/.predict/kevfit/models/<run>/kev.json` (temperatures, choice, tier means, KEV_REF, checkpoint path + sha256) → copied into the Run manifest as `model`.
- `experiments/kev-football-v1.toml` and `kev-zero-shot.toml` (`rows = "baseline"`: the init checkpoint's rows from the same Modal run; MLX checkpoint `jaredpalmer/kev-4b`).
- `kevfit kev-score <run> --split development`: MLX on the first 200 development records vs the Modal rows → `drift.json` (max |Δp| ≤ 0.02, mean ≤ 0.005). `--split test`: refuses without a passed drift check; scores once into `<run dir>/[baseline-]test/`. Uses kev `LocalPredictor` on MLX with the 512 context (`kev.benchmark --data` would skip >384-token records).
- Report: xG Tier ECE (classwise, 10 bins, mean over 5 tiers × 2 sides), tier reliability tables, MLX drift line under the verdict. `errors.jsonl` (top 100 test Matches by result Log-Loss, with State) written by `kevfit predict` for every Run.

## Runbook

1. Main: `uv run modal run vendor/kev/kev_modal.py::train --data $DATA --name kev-football-v1 --shared-prefix $SP --timeout <08 projection × 1.3>` (scores fine-tuned + zero-shot baseline on calibration/development).
2. Pull to the drive: `cd /Volumes/KINGSTON/kev-lab && uv run --project ~/Documents/personal/predict modal run ~/Documents/personal/predict/vendor/kev/kev_modal.py::pull --name kev-football-v1 --checkpoint`.
3. `uv run kevfit run kev-football-v1`; `uv run kevfit run kev-zero-shot`.
4. Mac: `uv sync --extra kevfit --extra kev-mlx` + `uv pip install "kev @ git+https://github.com/jaredpalmer/kev@0588f85f17efe63b02b759afce26e2a40e5fad52"`; `uv run kevfit kev-score kev-football-v1 --split development` (and for kev-zero-shot).
