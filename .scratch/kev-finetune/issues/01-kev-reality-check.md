# Kev reality check: repo, kev-4b, fine-tune format, MLX on M2 24 GB

Type: research
Status: resolved
Blocked by: none

## Question

Does `jaredpalmer/kev` exist and work as the research doc claims? Establish: kev-4b checkpoint availability, size on disk and base model; the exact training JSONL schema (`state`, `questions`, `choice`/`score`/`noul` fields, `criteria` format, `answer` encoding for score); whether one record can carry multiple questions and how loss is combined; fine-tune CLI/skill (`kev-finetune`), hyperparameters (epochs, LR, adapter rank), `plan_size.py`; how temperature calibration is fitted (per question type? per question?) and what `kev.evaluate` reports; zero-shot inference API; and whether training kev-4b on MLX fits an Apple M2 with 24 GB RAM and ~14 GB free disk (peak memory, wall time per 1k records).

## Answer

Kev is real ([findings](https://github.com/Aditya1942/predict/blob/research/kev-reality-check/research/findings.md)). kev-4b = rank-16 LoRA + head on Qwen3.5-4B-Base (adapter 0.16 GB, base 9.34 GB). Schema uses `label` (not `answer`); score label 0-based; multi-question records OK (CE averaged). **State > 384 tokens dropped** unless `--max_state` raised. Own splits = `train/calibration/development.jsonl`; test scored separately via `kev.benchmark --data`. **One global temperature** pooled across all questions, fit on calibration split. Defaults: 1 epoch, lr 2e-5 from kev-4b, 2000 replay records. **MLX is serving-only; Mac training is PyTorch MPS fp32 (~18.7 GB) → likely OOM on 24 GB, disk too tight.** Realistic: train on Modal, serve locally on MLX; or kev-0.8b locally.
