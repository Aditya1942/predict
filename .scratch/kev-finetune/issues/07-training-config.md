# Training configuration

Type: grilling
Status: resolved
Assignee: aditya
Blocked by: 06, 10

## Question

Training recipe for kev-4b on this Mac: epochs (1 vs 2), learning rate, adapter settings, batch/sequence limits, checkpoint retention given the disk, temperature calibration scope (per question) on the val split, and the zero-shot run setup. What's the fallback if kev-4b won't fit (kev-0.8b? remote)?

## Context from resolved tickets

Training runs on Modal free credits, not this Mac (Training compute venue). Train = 2015/16–2022/23 (~14.5k records); calibration 2023/24 fits the one global temperature; development 2024/25. No refit on later seasons before test.

## Context from "State JSON schema and question design"

`--max_state 512` (states ≈ 475 tokens). 4 questions/record → Qwen3.5 hybrid runs ~4 state×question rows per record; check whether kev's shared-prefix option avoids repeating the state. kev pads to batch max only; consider `--length_sort`. One global temperature pools choice/score/noul — decide whether to also fit per-question temperatures outside kev.

## Facts checked (kev source, 2026-12-08)

- The stock `kev_modal.py::train` never passes `--max_state`, so the default of 384 (`kev/model.py`) applies and every record (~475 tokens) would be dropped.
- The kev-4b `training_config.json` recipe: lr 2e-5, batch 2, accum 4, checkpointing 1, LoRA r16 all targets, weights fp32, 1 epoch.
- Wrapper defaults: replay 2000, `p_none_pair` 0.25, regression 300, a baseline (zero-shot kev-4b) on development with its own temperature, timeout 3 h (container cap 4 h), H100. `kev.train` defaults `p_none` 0.1, `p_distract` 0.15, `p_none_distract` 0.12.
- `--shared_prefix` is exact but defaults to on only with `--full_ft`; it is untested with LoRA. kev is Apache-2.0.

## Answer

Resolved with user, 2026-12-08 (grilling).

- **Wrapper**: vendor `kev_modal.py` into the repo (Apache notice kept, pinned `KEV_REF`), patched to pass `--max_state 512`, `--shared_prefix`, the perturbation flags and `--max_steps`.
- **Recipe**: `--init_from jaredpalmer/kev-4b` with its own settings (lr 2e-5, batch 2, accum 4, checkpointing 1, fp32 weights, H100), 1 epoch, seed 0. No lr sweep.
- **Replay 0 and regression 0**: forgetting general skill doesn't matter here.
- **Perturbations off**: `p_none`, `p_distract`, `p_none_distract`, `p_none_pair` = 0 (the option sets are fixed and closed).
- **Loss**: plain CE. `ord_w` > 0 for the xG tiers is a candidate ablation (Evaluation protocol).
- **Shared prefix**: `--shared_prefix 1` only if a 16-record parity test (loss/logits vs 0) passes; otherwise off. No `--length_sort`.
- **Smoke run first**: about 300 steps on the real train file to run the parity test and measure H100 throughput, then project the full 14.5k epoch against ~7 H100-h/month. Main run timeout = projection + 30%.
- **Over-budget fallback order**: shared prefix → chain months on the same account via `--init_from` → drop the oldest train seasons → kev-0.8b.
- **Temperature**: kev's global T stays in the checkpoint. Also fit 4 per-question temperatures outside kev on calibration 2023/24. Both are reported on development; the one with better Log-Loss is used for test.
- **Zero-shot**: the wrapper's built-in baseline (kev-4b, T fitted on calibration, scored on development).
- **Checkpoints**: only the final LoRA + head per run (~0.16 GB) on the Modal volume, pulled to `/Volumes/KINGSTON/kev-lab/runs/<name>`. Names are immutable (`kev-football-v1`, ...). No snapshots.
- **Test scoring**: 2025/26 is scored once at the end, locally via MLX on the Mac, with the chosen temperature. A 200-record development spot check against the Modal scores guards against MLX/CUDA drift (tolerance set by Evaluation protocol).
