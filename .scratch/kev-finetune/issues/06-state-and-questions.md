# State JSON schema and question design

Type: grilling
Status: resolved
Assignee: aditya
Blocked by: 01, 05

## Question

What does one Kev record look like: state field names, nesting, rounding/token budget, whether team names appear (ablation default), odds placement; the `choice` H/D/A criteria wording; xG tier boundaries for `score` (fixed 0.75/1.25/1.75/2.5 vs train-set quantiles) and the midpoints used to turn tier probabilities into continuous xG (fixed vs empirical in-bucket means from train); the `noul` Over 2.5 label; one multi-question record vs separate records per question.

## Context from resolved research

Kev drops states over **384 tokens** by default (`--max_state` raisable; request max 2048) → compact flat state. Field is `label`, score label 0-based. One global temperature pooled across choice/score/noul → consider whether mixing question types in one model hurts calibration.

## Context from "Feature definitions and point-in-time contract"

Features fixed: rolling 5/10 npxG/npxGA/GF/GA with `n`, deep_share, PPDA own/allowed, days_since_last_league_match, Pi-ratings, DC λ_home/λ_away/p_H/D/A/p_over2.5, de-vigged pre-match 1X2 + O/U 2.5 odds (nullable). Missing history = null + `n`.

## Answer

Resolved with user, 2026-12-08 (grilling).

- **Record shape**: one record per Match, four questions:
  - `result` (choice): options `home` / `draw` / `away`, descriptions "Home team wins after 90 minutes plus stoppage time" / "Level after 90 minutes plus stoppage time" / "Away team wins …". Instructions: "Predict the full-time result of this football match from the pre-match state."
  - `home_xg`, `away_xg` (score): 5 xG Tiers, fixed boundaries <0.75 / 0.75–1.25 / 1.25–1.75 / 1.75–2.5 / ≥2.5, label 0-based; boundaries in criteria text. Instructions in the same style ("Predict the home team's xG tier …").
  - `over_2_5` (noul): label = total goals ≥ 3, hard true/false, no soft `target`. No BTTS or other questions.
- **xG target**: Understat team xG including penalties (same target for LightGBM regression). Continuous xG = Σ p_k · m_k from per-option probs, m_k = empirical mean xG within tier k on the train split. Spec reports train tier frequencies.
- **No team names, date or season** in the main state (pretraining-memory leakage); `league` kept. "With names" is an ablation.
- **State format**: passed as dict (kev `render` → YAML-like lines). Nested readable keys, fixed order `league, home{…}, away{…}, dixon_coles{…}, market{…}`. Missing values `None` (renders empty); window `n` disambiguates.
- **Odds**: `market` block of de-vigged probabilities `p_home/p_draw/p_away/p_over_2_5`. "No odds" / "no DC" ablations drop the whole block.
- **Rounding**: probabilities, xG/goal rates, deep_share, Pi, λ to 2 dp; PPDA 1 dp; `n_*`, `rest_days` ints. LightGBM gets the same rounded values.
- **Length**: `--max_state 512`. Measured (Qwen3.5-4B-Base tokenizer, kev render): nested readable ≈ 475 tokens, +names ≈ 490. Builder renders every record with kev's `render` + tokenizer and **fails the build** if any exceeds max_state; reports max/p99.
- **Cost note for Training configuration**: kev pads to batch max only (not to max_state); Qwen3.5 hybrid runs state × question rows, so cost ≈ state length × 4 unless shared-prefix applies (untraced).
- Glossary: added **State**, **xG Tier**.
