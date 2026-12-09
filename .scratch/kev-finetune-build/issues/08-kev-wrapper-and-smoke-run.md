# 08: Kev wrapper and smoke run

Spec: `docs/superpowers/specs/2026-12-08-kev-finetune.md`.

**What to build:** The vendored, patched Modal wrapper runs a ~300-step kev-4b smoke run on the real train file, settling shared-prefix on/off and projecting the full-epoch cost against the monthly free credit. HITL: needs the user's Modal account.

**Blocked by:** 06 Kev State and JSONL

**Status:** code ready; smoke run blocked on (a) Understat train seasons, (b) your Modal account

- [x] Wrapper vendored with Apache NOTICE, `KEV_REF` pinned, excluded from lint and wheel; passes `--max_state 512`, `--shared_prefix`, perturbation flags (all 0), `--max_steps`
- [x] Recipe: init from kev-4b, lr 2e-5, batch 2, accum 4, checkpointing 1, fp32, H100, seed 0, replay 0, regression 0, plain CE
- [ ] 16-record shared-prefix parity test (loss/logits) result recorded; prefix on only if it passes
- [ ] Throughput measured; full-epoch projection and main-run timeout (projection + 30%) recorded on this ticket; fallback ladder step chosen if over budget

## Progress

- `vendor/kev/kev_modal.py` (+ `LICENSE`, `NOTICE`): copy of kev `skills/kev-finetune/scripts/kev_modal.py` at 0588f85, every change marked `kevfit`. KEV_REF pinned 0588f85f17efe63b02b759afce26e2a40e5fad52. Ruff `extend-exclude = ["vendor"]`; not in the wheel.
- Passes `--max_state 512` to training **and** to partition checks and scoring: kev's default 384-token context would drop / reject every kevfit record (~480 tokens) at train time and in `LocalPredictor` scoring.
- `train` defaults = kevfit recipe: lr 2e-5, batch 2, accum 4, replay 0, regression 0, p_none / p_distract / p_none_distract / p_none_pair 0, ord_w 0, epochs 1, seed 0. Checkpointing, fp32 weights and LoRA shape come from the kev-4b checkpoint's own args (`--dtype bf16` autocast, as upstream).
- New: `parity` entrypoint (16 train records, rows vs shared prefix, fp32 and bf16; pass = bf16 max |Δlogit| ≤ 0.02 and rel |Δloss| ≤ 1e-3); `--no-score` smoke mode recording `train_seconds`; `train_seconds` in every result.

## Runbook (HITL)

Prereqs: `uv sync --extra kevfit --extra modal`; `uv run modal token new` (your account); Understat backfill done; `uv run kevfit build` → `DATA=~/.predict/kevfit/kev/<snapshot>-v4/main`.

1. Parity: `uv run modal run vendor/kev/kev_modal.py::parity --data $DATA --name kevfit-parity-1` → record JSON here; PASS → SP=1 else SP=0.
2. Smoke: `uv run modal run vendor/kev/kev_modal.py::train --data $DATA --name kevfit-smoke-1 --max-steps 300 --shared-prefix $SP --no-score --timeout 3600`.
3. Projection: steps/epoch = ceil(train records / 8); epoch seconds ≈ train_seconds / 300 × steps; add scoring (calibration + development for fine-tuned and baseline ≈ 4 × ~1.8k records; measure on the main run). Main timeout = projection × 1.3. H100 ≈ $3.95/h vs ~$30/month credit.
4. Over budget → fallback ladder: shared prefix → chain months via `--init-from <run>` → drop oldest train seasons → kev-0.8b.
