# 06: Kev State and JSONL

Spec: `docs/superpowers/specs/2026-12-08-kev-finetune.md`.

**What to build:** `kevfit build` writes Kev training/calibration/development JSONL and a test JSONL: one record per Match, rendered State, four questions, guarded by the 512-token length gate.

**Blocked by:** 04 Pi-ratings; 05 Dixon-Coles features and DC Reference Row

**Status:** done (code); real JSONL waits for the Understat train seasons

- [x] Splits by football-data season label: warm-up 2014/15 (no records), train 2015/16–2022/23, calibration 2023/24, development 2024/25, test 2025/26
- [x] State key order `league, home{…}, away{…}, dixon_coles{…}, market{…}`; no names, dates or seasons; rounding per spec; missing → None
- [x] Questions `result` (choice), `home_xg`/`away_xg` (5 xG Tiers, 0-based labels, boundaries in criteria), `over_2_5` (noul, goals ≥ 3) with spec wording
- [~] Train in-tier mean xG and tier frequencies computed and reported
- [x] Every record rendered with kev `render` + Qwen3.5-4B-Base tokenizer; build fails if any exceeds 512 tokens; max and p99 reported
- [x] Ablation switches: drop `market`, drop `dixon_coles`, add team names

## Progress

- `src/kevfit/state.py`: `fields` (rounded State columns; LightGBM reads the same), `state`, `records`, `render` (copy of kev.api.render at 0588f85), `qwen_counter` (tokenizer.json of Qwen3.5-4B-Base at kev's ADMISSION_TOKENIZER revision, via `tokenizers`; count = 1 + tokens, as kev.rounds.state_lengths), `gate`, `tier_stats`, `continuous_xg`, `write`.
- `kevfit build [--variant main|no-market|no-dc|names]` → `~/.predict/kevfit/kev/<snapshot>-v<FEATURE_VERSION>/<variant>/{train,calibration,development,test}.jsonl` + `build.json` (counts, max/p99 tokens, train tier frequencies and m_k).
- Records carry `_meta.id` = match_id (kev keeps a record's own `_meta`). Matches without Understat xG on both sides get no record. Warm-up refuses records.
- Layout change: flat keys (`npxg_for_last_10`) gave max 543 tokens → windows nested (`last_10: {npxg_for: …}`), DC λ keys `goals_home/away`.
- Real lengths (development + test, 3,503 records): main max 482 / p99 478; no-market 434; no-dc 410; names 495. All ≤ 512.
- Found + fixed: DC promoted-team fallback averaged a `set` difference → order followed PYTHONHASHSEED → ULP diffs across processes (breaks bitwise reproducibility). Now sorted; FEATURE_VERSION 4; cross-process hash test added.
- Pending: train tier frequencies / m_k print on the first build after the Understat backfill (build currently stops with "no train Matches with Understat xG").
