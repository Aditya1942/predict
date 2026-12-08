# Research: Kev reality check (ticket 01)

Checked against jaredpalmer/kev main @ 0588f85 (2026-12-03), HF cards, code. [V]=verified, [NF]=not found, [I]=inference.

1. Checkpoint [V]: kev-4b = rank-16 LoRA adapter + small head on Qwen/Qwen3.5-4B-Base, Hub tag v1.0, shipped temperature 2.41. Adapter 0.16 GB; base 9.34 GB. kev-0.8b: 0.07 GB adapter, 1.77 GB base. Not on PyPI (`pip install kev` = unrelated pkg); install from source.
2. Schema [V]: `{state, questions:{id:{type, instructions, criteria, label}}}`.
   - choice: criteria `{name: desc|null}`, label = option name.
   - score: criteria list ordered low->high, label = 0-based index.
   - noul: label true/false; optional soft `target`.
   - Many questions per record OK; loss = CE averaged over record's questions.
   - Training drops any state > 384 tokens (request max 2048) unless `--max_state` raised.
3. Workflow [V]: kev-finetune skill trains on Modal; defaults 1 epoch, lr cap 5e-5, 2000 replay records mixed in, H100, ~$1 / 12-15 min for 400-1000 records.
   - Own splits supported: dir with train.jsonl, calibration.jsonl, development.jsonl. No test partition; score test via `kev.benchmark --data`.
   - split_data.py: 70/15/15 seeded random, grouped by state. plan_size.py: paired sample-size calculator.
   - kev.train manual: lr default 2e-4 (README: 2e-5 when starting from kev-4b), rank 16, fp32 default.
4. Calibration [V]: one global temperature, fit on calibration split by min log-loss, pooled across all question types. Development reports raw vs calibrated accuracy/Brier per question. kev.evaluate = hypothesis-test script; metrics tool is kev.benchmark.
5. Inference [V]: kev.serve -> POST /v1/systemone (TypeSafe SDK) or in-process LocalPredictor. Per-option probabilities; score = expected 0-based level; noul = P(true); KEV_TEMPERATURE=1.0 gives raw probs.
6. M2 / 24 GB / 14 GB disk:
   - MLX = serving only [V]; Mac training = PyTorch MPS, README calls it slow for Qwen3.5 bases [V].
   - 4B fp32 ~18.7 GB [I] -> likely OOM; 9.3 GB base + env -> disk too tight [I]. No Mac wall-times [NF].
   - Options: train 4B on Modal + serve locally via MLX; or kev-0.8b locally.

Brief errors: uses "answer" (must be `label`); rich nested state ignores 384-token limit; "stratified" splits (actually random by state); temperature on "validation" (actually separate calibration split); kev.evaluate != Brier tool (kev.benchmark); "24-32 GB Macs" (card: 32 GB, serving).

Sources: https://github.com/jaredpalmer/kev ; skills/kev-finetune/{README.md,references/data-format.md} ; docs/model-cards/kev-4b.md ; https://huggingface.co/jaredpalmer/kev-4b ; https://huggingface.co/Qwen/Qwen3.5-4B-Base ; https://docs.typesafe.ai/api
