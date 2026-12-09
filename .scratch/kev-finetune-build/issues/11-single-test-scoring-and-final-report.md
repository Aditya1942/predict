# 11: Single test scoring and final report

Spec: `docs/superpowers/specs/2026-12-08-kev-finetune.md`.

**What to build:** Every Run is scored on 2025/26 exactly once and the final results report is committed. HITL: the user confirms the Run set is frozen before scoring.

**Blocked by:** 10 Ensemble, ablations and verdict

**Status:** waits for 10; HITL

- [ ] User confirms the frozen Run list and chosen temperatures before any test prediction
- [ ] Kev test scored locally via MLX; test-scoring time in each manifest
- [ ] Final report committed with all sections and the verdict
- [ ] If Kev wins, a follow-up note to revisit CLI integration / ADR 0001 is added; otherwise none

## Runbook

1. You confirm the frozen Run list + chosen temperatures (`~/.predict/kevfit/models/*/kev.json`, `meta.json`).
2. Kev: `uv run kevfit kev-score <run> --split test` (MLX, once) then `uv run kevfit predict <run> --split test`; others: `uv run kevfit predict <run> --split test` (LightGBM loads its models, ensemble last).
3. `uv run kevfit report` → commit `docs/kevfit-results.md`.
