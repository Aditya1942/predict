# Training compute venue

Type: grilling
Status: resolved
Blocked by: none

## Question

Research ("Kev reality check") shows MLX is serving-only and Mac training is PyTorch MPS fp32 (~18.7 GB for 4B) — likely OOM on this M2 24 GB with ~14 GB free disk. Where does fine-tuning run: (a) Modal H100 (~$1/run, kev-finetune's native path) then serve/evaluate locally via MLX; (b) kev-0.8b locally on MPS; (c) another rented GPU; (d) free disk / try 4B locally with reduced precision? This reopens the charting choice "Local Apple Silicon MLX".

## Context (user, 2026-12-08)

User has an external SSD for model storage. It removes the disk limit (point `HF_HOME` / checkpoint dir at it) but not the ~18.7 GB fp32 training-memory limit on 24 GB RAM. It is needed for local serving or evaluation of kev-4b (base model 9.3 GB) on any option.

## Correction (kev source check, 2026-12-08)

`kev.train` has `--weights_dtype bf16` (frozen base in bf16, ~8 GB for 4B; LoRA + head stay fp32), `--checkpointing 1` and `--device mps`. So the earlier "fp32 ~18.7 GB → OOM" finding only holds for the defaults. With bf16 + checkpointing + batch 1, a 4B LoRA run probably fits in 24 GB (not measured). The real cost is speed: the kev-finetune skill says Qwen3.5 DeltaNet kernels "on a Mac they are slow", and the README calls the Mac path slow. There are no M2 numbers; a rough guess is many seconds per record, so ~1–2 days per epoch on ~20k records. A 4B test-set eval through MLX takes hours, which is fine. Before deciding, run a ~20-step timing test: `kev.train --device mps --weights_dtype bf16 --checkpointing 1 --batch 1 --max_steps 20`, with the model and cache on the SSD.

## Option: Windows laptop (GTX 1650 Ti 4 GB, Ryzen 5, 16 GB RAM), back-of-envelope only, not measured

- kev-4b: not possible on the GPU (bf16 weights ~8 GB > 4 GB of VRAM). CPU training would take weeks.
- kev-0.8b: the README says batch 1 in bf16 fits a 4 GB GPU. Risks: Turing has no native bf16 and the 1650 Ti has no tensor cores, the DeltaNet kernels need Triton (not official on Windows; use WSL2 or triton-windows), and Windows itself takes ~0.5 GB of VRAM. Estimate: ~3–6 s/record, so ~1–1.5 days per epoch on 20k records.

## Measured: kev-4b on M2 24 GB (2026-12-08)

The run: `kev.train --init_from jaredpalmer/kev-4b --device mps --weights_dtype bf16 --checkpointing 1 --batch 1 --accum 8 --max_steps 3` on 24 synthetic records (374-token state, 4 questions). The code and venv are in `~/kev-lab/kev`; the HF cache and run output are in `/Volumes/KINGSTON/kev-lab/`.
- It fits in memory: peak MPS 9.0 GB, peak process footprint 19.5 GB, no swap.
- Step times were 659 / 578 / 499 s per 8 records, about **60 s per record**, on the reference-PyTorch DeltaNet path (fla and causal_conv1d are CUDA-only).
- That is about **14 days per epoch** on 20k records, so local 4B training is not viable. kev-0.8b scaled by parameter count would be about 2–3 days per epoch (estimate).
- With no fast kernels, the GTX 1650 Ti would be no better.

## Answer

Fine-tune kev-4b on **one Modal account using the free Starter credits** ($30/month, ~7 H100-hours; est. 2–4 h per 20k-record epoch). The Mac (code in `~/kev-lab/kev`, HF cache and runs on `/Volumes/KINGSTON/kev-lab/`) handles data building, the baseline, and Kev evaluation/serving via MLX. If a run exceeds a month's credit, chain it across months on the **same** account with `--init_from` (LoRA has no true resume: the optimizer state and OneCycle schedule restart). Rejected: local M2 training (measured ~60 s/record), the GTX 1650 Ti, multi-account hopping (ToS), and mixing T4/H100 providers. Keep runs small: 1 epoch, short ablations of ~2k records.
